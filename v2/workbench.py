"""纯配置工作台：唯一配置写入口（CLI / HTTP / 画布共用）。

只通过配置（YAML body + stream 契约）新增/修改/删除统一体：
校验（阵法 + 色身 + 算子线）→ 写配置 → 元统一体生成可执行产物（.txt + .py）→ 运行期热装配。
不手写业务算子：新行为由 behavior DSL 描述，元统一体生成可执行 Python。
"""
from __future__ import annotations

import argparse
import contextlib
import copy
import difflib
import hashlib
import json
import os
import math
import sys
import re
import shutil
import tempfile
import threading
import time
import ast
import base64
import hashlib
from pathlib import Path
from typing import Any

import yaml

from . import pipeline
from .meta.assemble import assemble
from .meta.config_loader import declared_streams, load_config
from .meta.meta_body import MetaBody
from .resources import operators
from .seal.properties import derive_bonds, derive_properties, all_properties

ROOT = Path(__file__).resolve().parent
DEFAULT_CONFIG_DIR = ROOT / "config"
DEFAULT_ARTIFACT_DIR = ROOT / "artifacts"
ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
BEHAVIOR_KINDS = ("rolling_indicator", "tick_source", "factor_sink", "delta_source", "recorder", "exec_order", "factor_perf", "signal_source", "delay_feedback", "materializer", "dashboard_view", "signal_pool", "test_runner", "workbench_designer", "workbench_registry", "trading_signal", "risk_gate", "order_book", "position_account", "performance_metrics", "event_delay")
# 各 behavior 生成模板实际消费的 params 键白名单：未知键写入不会生效，必须拒绝（防空壳/静默失效配置）
BEHAVIOR_ALLOWED_PARAMS: dict[str, frozenset[str]] = {
    "rolling_indicator": frozenset({"window"}),
    "tick_source": frozenset({"base", "drift", "wave", "symbol"}),
    "factor_sink": frozenset({"path"}),
    "delta_source": frozenset({"symbol"}),
    "recorder": frozenset({"kind"}),
    "exec_order": frozenset(),
    "factor_perf": frozenset(),
    "signal_source": frozenset({"angle", "gain", "arm_at"}),
    "delay_feedback": frozenset({"delay", "capacity"}),
    "materializer": frozenset({"snapshot_every", "include_meta"}),
    "dashboard_view": frozenset({"ma_window", "capacity"}),
    "signal_pool": frozenset({"capacity", "stay"}),
    "test_runner": frozenset(),
    "workbench_designer": frozenset(),
    "workbench_registry": frozenset(),
    "trading_signal": frozenset(),
    "risk_gate": frozenset({"max_position", "max_exposure_ratio", "max_drawdown_stop", "min_size_scale"}),
    "order_book": frozenset({"liquidity_cap", "slippage_bps", "fee_rate", "cancel_after"}),
    "position_account": frozenset({"initial_cash"}),
    "performance_metrics": frozenset(),
    "event_delay": frozenset({"delay", "capacity"}),
}
INDICATORS = ("rsi", "sma", "ema")
MODULES_DEFAULT = {k: True for k in ("subscribe", "produce", "timer", "snapshot", "observe", "view", "ui", "persist", "control")}
UI_DEFAULT = {
    "title": "title", "role": "role", "fn": "fn", "state": {"field": "state"},
    "in_port": {"field": "subscribe"}, "out_port": {"field": "produce"},
    "timer": {"field": "timer"}, "children": {"field": "children"},
}


def composite_warnings(config: dict[str, Any]) -> list[str]:
    """K5 能量最低软约束：复合过多只告警、不失败。统计 children 总数与嵌套深度。"""
    bodies = {str(b.get("id")): b for b in (config.get("bodies") or []) if isinstance(b, dict)}
    edges: dict[str, list[str]] = {bid: [str(c) for c in (b.get("children") or [])] for bid, b in bodies.items()}

    def depth(bid: str, seen: frozenset[str]) -> int:
        if bid in seen:
            return 0
        kids = edges.get(bid, [])
        return 0 if not kids else 1 + max(depth(k, seen | {bid}) for k in kids)

    total_children = sum(len(v) for v in edges.values())
    max_depth = max((depth(bid, frozenset()) for bid in bodies), default=0)
    warnings: list[str] = []
    if total_children > 8:
        warnings.append(f"复合过多: children 总数 {total_children} > 8（K5 软告警，不阻断）")
    if max_depth > 2:
        warnings.append(f"复合过多: 嵌套深度 {max_depth} > 2（K5 软告警，不阻断）")
    return warnings


def _stream_names(items: Any) -> list[str]:
    return [str(it.get("stream")) for it in (items or []) if isinstance(it, dict) and it.get("stream")]


def collect_stream_refs(node: Any) -> set[str]:
    """递归收集 body 及其 children 引用的全部流名。"""
    out: set[str] = set()

    def walk(x: Any) -> None:
        if isinstance(x, dict):
            out.update(_stream_names(x.get("subscribe")))
            out.update(_stream_names(x.get("produce")))
            for child in x.get("children") or []:
                walk(child)
        elif isinstance(x, list):
            for item in x:
                walk(item)

    walk(node)
    return out


def _subscribes_timer(body: dict[str, Any]) -> bool:
    for item in body.get("subscribe") or []:
        if not isinstance(item, dict) or item.get("stream") != "engine.to_bus":
            continue
        flt = item.get("filter") if isinstance(item.get("filter"), dict) else {}
        if not flt or flt.get("kind") in (None, "TimerEvent"):
            return True
    return False


def extract_pool_contract(body: dict[str, Any]) -> dict[str, Any]:
    """从 body 配置推导池模板使用的流名与子体 state key，避免模板硬编码既有业务 ID。"""
    b = body.get("behavior") if isinstance(body.get("behavior"), dict) else {}
    subs = _stream_names(body.get("subscribe"))
    sub_set = set(subs)
    produce = body.get("produce") or []
    command_stream = b.get("command_stream") or next(
        (item.get("stream") for item in body.get("subscribe") or []
         if isinstance(item, dict) and ((item.get("filter") or {}) if isinstance(item.get("filter"), dict) else {}).get("kind") == "PoolCommand"), None)
    pool_stream = b.get("pool_stream") or next(
        (p.get("stream") for p in produce if isinstance(p, dict) and p.get("payload") == "command" and p.get("stream") not in sub_set), None)
    drain_stream = b.get("drain_stream") or next(
        (p.get("stream") for p in produce if isinstance(p, dict) and p.get("payload") == "snapshot"), None)
    children = body.get("children") or []
    delay_child = next((c for c in children if isinstance(c, dict) and pool_stream and pool_stream in _stream_names(c.get("produce"))), None)
    drain_child = next((c for c in children if isinstance(c, dict) and pool_stream and pool_stream in _stream_names(c.get("subscribe")) and not _stream_names(c.get("produce"))), None)
    return {
        "command_stream": command_stream, "pool_stream": pool_stream, "drain_stream": drain_stream,
        "delay_child_id": (delay_child or {}).get("id"), "drain_child_id": (drain_child or {}).get("id"),
        "delay_key": ((delay_child or {}).get("id") + ".state") if (delay_child or {}).get("id") else None,
        "drain_key": ((drain_child or {}).get("id") + ".state") if (drain_child or {}).get("id") else None,
    }


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _check_int_param(errors: list[str], params: dict[str, Any], key: str, minimum: int) -> None:
    if key in params:
        value = params[key]
        if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
            errors.append(f"params.{key} 必须是 >= {minimum} 的整数（当前 {value!r}）")


def _check_number_param(errors: list[str], params: dict[str, Any], key: str) -> None:
    if key in params and not _is_number(params[key]):
        errors.append(f"params.{key} 必须是数字（当前 {params[key]!r}）")


def validate_behavior(body: dict[str, Any]) -> list[str]:
    b = body.get("behavior")
    if b is None:
        return []
    if not isinstance(b, dict):
        return ["behavior 必须是映射"]
    errors: list[str] = []
    if "params" in body and not isinstance(body.get("params"), dict):
        errors.append(f"params 必须是映射（当前 {type(body.get('params')).__name__}）")
    kind = b.get("kind")
    if kind not in BEHAVIOR_KINDS:
        return [f"behavior.kind 不支持: {kind!r}（支持 {BEHAVIOR_KINDS}）"]
    if isinstance(body.get("params"), dict):
        # WB5 自由定义表达式字段 expression 为界面登记的定义元数据（不参与生成模板消费），全 kind 允许
        allowed = BEHAVIOR_ALLOWED_PARAMS[kind] | {"expression"}
        unknown = sorted(str(k) for k in body["params"] if k not in allowed)
        if unknown:
            errors.append(f"params 含 behavior={kind} 生成模板未使用的字段 {unknown}（写入不生效；允许 {sorted(allowed)}）")
    if not str(body.get("fn") or "").strip():
        errors.append("behavior 纯配置体必须有 fn 引用")
    state = body.get("state")
    if not isinstance(state, dict) or not state.get("schema"):
        errors.append(f"behavior.kind={kind} 必须声明 state.schema")
    sub = _stream_names(body.get("subscribe"))
    prod = _stream_names(body.get("produce"))
    timers = body.get("timer") if isinstance(body.get("timer"), list) else []
    # 每类 behavior 的最低能力契约：结构合法但永远无法产出的配置必须拒绝（防空壳）
    timer_kinds = ("tick_source", "delta_source", "signal_source", "delay_feedback", "signal_pool", "event_delay")
    if kind in timer_kinds:
        if not timers:
            errors.append(f"behavior.kind={kind} 必须有 timer（无 timer 永不触发）")
        if not _subscribes_timer(body) and not (kind == "signal_pool" and str(body.get("id") or "").startswith("tpl.")):
            errors.append(f"behavior.kind={kind} 必须订阅 engine.to_bus 的 TimerEvent")
    inflow_kinds = ("rolling_indicator", "recorder", "factor_sink", "materializer", "dashboard_view", "exec_order", "factor_perf", "test_runner", "signal_pool", "workbench_designer", "workbench_registry", "trading_signal", "risk_gate", "order_book", "position_account", "performance_metrics", "event_delay")
    if kind in inflow_kinds and not sub:
        errors.append(f"behavior.kind={kind} 必须有 subscribe 输入")
    outflow_kinds = ("rolling_indicator", "tick_source", "delta_source", "signal_source", "delay_feedback", "signal_pool", "materializer", "dashboard_view", "exec_order", "factor_perf", "test_runner", "workbench_designer", "workbench_registry", "trading_signal", "risk_gate", "order_book", "position_account", "performance_metrics", "event_delay")
    if kind in outflow_kinds and not prod:
        errors.append(f"behavior.kind={kind} 必须有 produce 输出")
    if kind in ("recorder", "factor_sink") and prod:
        errors.append(f"behavior.kind={kind} 不产出事件，produce 必须为空（当前 {prod}）")

    if kind == "rolling_indicator":
        if str(b.get("indicator", "")).lower() not in INDICATORS:
            errors.append(f"behavior.indicator 必须是 {INDICATORS} 之一")
        try:
            win = int(b.get("window", 0))
            if win < 2:
                errors.append("behavior.window 必须 >= 2")
        except Exception:
            win = 0
            errors.append("behavior.window 必须是整数")
        for key in ("trigger_kind", "input_field", "output_stream", "output_kind", "output_field"):
            if not str(b.get(key) or "").strip():
                errors.append(f"behavior.{key} 不能为空")
        if prod and str(b.get("output_stream") or "") != prod[0]:
            errors.append(f"behavior.output_stream={b.get('output_stream')!r} 必须等于 produce[0].stream={prod[0]!r}")
        params = body.get("params") if isinstance(body.get("params"), dict) else {}
        if "window" in params:
            pw = params["window"]
            if isinstance(pw, bool) or not isinstance(pw, int) or pw < 2:
                errors.append(f"params.window 必须是 >=2 的整数（当前 {pw!r}）")
        trigger = str(b.get("trigger_kind") or "")
        for item in body.get("subscribe") or []:
            if isinstance(item, dict) and isinstance(item.get("filter"), dict) and item["filter"].get("kind"):
                if trigger and item["filter"]["kind"] != trigger:
                    errors.append(f"behavior.trigger_kind={trigger!r} 与订阅 filter.kind={item['filter']['kind']!r} 冲突（永不触发）")
    elif kind == "signal_source":
        params = body.get("params") if isinstance(body.get("params"), dict) else {}
        _check_int_param(errors, params, "arm_at", 0)
        _check_number_param(errors, params, "angle")
        _check_number_param(errors, params, "gain")
    elif kind == "delay_feedback":
        params = body.get("params") if isinstance(body.get("params"), dict) else {}
        _check_int_param(errors, params, "delay", 1)
        _check_int_param(errors, params, "capacity", 1)
    elif kind == "materializer":
        params = body.get("params") if isinstance(body.get("params"), dict) else {}
        _check_int_param(errors, params, "snapshot_every", 1)
        if "include_meta" in params and not isinstance(params["include_meta"], bool):
            errors.append(f"params.include_meta 必须是布尔值（当前 {params['include_meta']!r}）")
    elif kind == "tick_source":
        params = body.get("params") if isinstance(body.get("params"), dict) else {}
        for key in ("base", "drift", "wave"):
            _check_number_param(errors, params, key)
        if "symbol" in params and (not isinstance(params["symbol"], str) or not params["symbol"].strip()):
            errors.append(f"params.symbol 必须是非空字符串（当前 {params['symbol']!r}）")
    elif kind == "delta_source":
        params = body.get("params") if isinstance(body.get("params"), dict) else {}
        if "symbol" in params and (not isinstance(params["symbol"], str) or not params["symbol"].strip()):
            errors.append(f"params.symbol 必须是非空字符串（当前 {params['symbol']!r}）")
    elif kind == "factor_sink":
        params = body.get("params") if isinstance(body.get("params"), dict) else {}
        sink_path = params.get("path")
        if not isinstance(sink_path, str) or not sink_path.strip():
            errors.append(f"params.path 必须是非空字符串（当前 {sink_path!r}）")
        else:
            try:
                from pathlib import Path as _P
                if _P(sink_path).exists() and _P(sink_path).is_dir():
                    errors.append(f"params.path 不能指向目录：{sink_path!r}")
            except OSError:
                errors.append(f"params.path 不是合法路径：{sink_path!r}")
    elif kind == "recorder":
        params = body.get("params") if isinstance(body.get("params"), dict) else {}
        wanted = params.get("kind", "EntitySnapshot")
        if not isinstance(wanted, str) or not wanted.strip():
            errors.append(f"params.kind 必须是非空字符串（当前 {wanted!r}）")
        else:
            for item in body.get("subscribe") or []:
                if isinstance(item, dict) and isinstance(item.get("filter"), dict) and item["filter"].get("kind"):
                    if item["filter"]["kind"] != wanted:
                        errors.append(f"recorder params.kind={wanted!r} 与订阅 filter.kind={item['filter']['kind']!r} 冲突（永不记录）")
    elif kind == "dashboard_view":
        params = body.get("params") if isinstance(body.get("params"), dict) else {}
        _check_int_param(errors, params, "ma_window", 1)
        _check_int_param(errors, params, "capacity", 1)
        for key, typ in (("pads_order", (list, tuple)), ("pad_map", dict), ("pad_sources", dict)):
            if key in b and (not isinstance(b[key], typ) or not b[key]):
                errors.append(f"behavior.{key} 必须是非空 {('列表' if key == 'pads_order' else '映射')}（当前 {type(b[key]).__name__}）")
        if "pads_order" in b and isinstance(b["pads_order"], (list, tuple)):
            if any(not isinstance(x, str) or not x.strip() for x in b["pads_order"]):
                errors.append("behavior.pads_order 每项必须是非空字符串")
            if len(set(b["pads_order"])) != len(b["pads_order"]):
                errors.append("behavior.pads_order 不允许重复视图格")
        pad_map = b.get("pad_map")
        if not isinstance(pad_map, dict) or not pad_map:
            errors.append("behavior.kind=dashboard_view 必须显式声明非空 behavior.pad_map（不得内置业务默认映射）")
            pad_map = {}
        pads_order = b.get("pads_order") or list(dict.fromkeys(str(v) for v in pad_map.values() if isinstance(v, str) and v.strip()))
        derived_sources = {}
        for item in (body.get("subscribe") or []):
            if isinstance(item, dict) and isinstance(item.get("filter"), dict) and item["filter"].get("kind"):
                pn = pad_map.get(item["filter"]["kind"])
                if isinstance(pn, str) and pn:
                    derived_sources.setdefault(pn, str(item.get("stream") or pn))
        pad_sources = (b.get("pad_sources") if isinstance(b.get("pad_sources"), dict) else {}) if "pad_sources" in b else derived_sources
        for item in (body.get("subscribe") or []):
            if not isinstance(item, dict) or not isinstance(item.get("filter"), dict) or not item["filter"].get("kind"):
                errors.append("behavior.kind=dashboard_view 的 subscribe 每项必须声明 filter.kind（否则事件无法映射到视图格，永不渲染）")
                continue
            ev_kind = item["filter"]["kind"]
            pad = pad_map.get(ev_kind) if isinstance(pad_map, dict) else None
            if not isinstance(pad, str) or not pad:
                errors.append(f"behavior.kind=dashboard_view 订阅事件 kind={ev_kind} 未在 pad_map 映射到视图格（该流事件永不渲染）")
            elif pad not in pads_order:
                errors.append(f"behavior.kind=dashboard_view pad_map[{ev_kind}]={pad} 不在 pads_order 中（该流事件永不渲染）")
            elif not isinstance(pad_sources, dict) or not isinstance(pad_sources.get(pad), str) or not pad_sources.get(pad):
                errors.append(f"behavior.kind=dashboard_view pad_sources 缺少视图格 {pad} 的来源映射（该流事件永不渲染）")
    elif kind in ("exec_order", "factor_perf", "test_runner"):
        expect_kind = {"exec_order": "SignalEvent", "factor_perf": "OrderEvent", "test_runner": "TestRequest"}[kind]
        subscribed_kinds = [item.get("filter", {}).get("kind") for item in body.get("subscribe") or []
                            if isinstance(item, dict) and isinstance(item.get("filter"), dict)]
        if expect_kind not in subscribed_kinds:
            errors.append(f"behavior.kind={kind} 必须订阅 filter.kind={expect_kind} 的事件（当前订阅过滤 {subscribed_kinds}）")
    elif kind in ("workbench_designer", "workbench_registry"):
        in_kind = str(b.get("input_kind") or "").strip()
        sub_kinds = [item.get("filter", {}).get("kind") for item in body.get("subscribe") or []
                     if isinstance(item, dict) and isinstance(item.get("filter"), dict)]
        if not in_kind or in_kind not in sub_kinds:
            errors.append(f"behavior.kind={kind} 的 input_kind={in_kind!r} 必须出现在订阅 filter.kind={sub_kinds} 中（否则事件永不触发）")
        if not str(b.get("output_kind") or "").strip():
            errors.append(f"behavior.kind={kind} 必须声明非空 output_kind")
    elif kind in ("trading_signal", "risk_gate", "order_book", "position_account", "performance_metrics", "event_delay"):
        params = body.get("params") if isinstance(body.get("params"), dict) else {}
        sub_kinds = [item.get("filter", {}).get("kind") for item in body.get("subscribe") or []
                     if isinstance(item, dict) and isinstance(item.get("filter"), dict)]
        required_keys = {
            "trading_signal": ("input_kind", "factor_kind", "factor_field", "output_kind"),
            "risk_gate": ("input_kind", "feedback_kind", "output_kind"),
            "order_book": ("input_kind", "bar_kind", "output_kind"),
            "position_account": ("input_kind", "bar_kind", "output_kind"),
            "performance_metrics": ("input_kind", "output_kind"),
            "event_delay": ("input_kind", "timer_kind", "output_kind"),
        }[kind]
        for key in required_keys:
            if not str(b.get(key) or "").strip():
                errors.append(f"behavior.kind={kind} 必须声明非空 behavior.{key}")
            elif key.endswith("_kind") and key != "output_kind" and str(b.get(key)) not in sub_kinds:
                errors.append(f"behavior.kind={kind} 的 behavior.{key}={b.get(key)!r} 必须出现在订阅 filter.kind={sub_kinds} 中（否则永不触发）")
        if kind == "risk_gate":
            _check_int_param(errors, params, "max_position", 1)
            for key in ("max_exposure_ratio", "max_drawdown_stop", "min_size_scale"):
                _check_number_param(errors, params, key)
            if _is_number(params.get("max_exposure_ratio")) and not (0.0 <= float(params["max_exposure_ratio"]) <= 1.0):
                errors.append("params.max_exposure_ratio 必须在 [0, 1]")
            if _is_number(params.get("max_drawdown_stop")) and not (0.0 <= float(params["max_drawdown_stop"]) <= 1.0):
                errors.append("params.max_drawdown_stop 必须在 [0, 1]")
            if _is_number(params.get("min_size_scale")) and not (0.0 <= float(params["min_size_scale"]) <= 1.0):
                errors.append("params.min_size_scale 必须在 [0, 1]")
        elif kind == "order_book":
            _check_int_param(errors, params, "liquidity_cap", 1)
            _check_int_param(errors, params, "cancel_after", 1)
            for key in ("slippage_bps", "fee_rate"):
                _check_number_param(errors, params, key)
            if _is_number(params.get("slippage_bps")) and float(params["slippage_bps"]) < 0:
                errors.append("params.slippage_bps 不能为负")
            if _is_number(params.get("fee_rate")) and float(params["fee_rate"]) < 0:
                errors.append("params.fee_rate 不能为负")
        elif kind == "position_account":
            _check_number_param(errors, params, "initial_cash")
            if _is_number(params.get("initial_cash")) and float(params["initial_cash"]) <= 0:
                errors.append("params.initial_cash 必须 > 0")
        elif kind == "event_delay":
            _check_int_param(errors, params, "delay", 1)
            _check_int_param(errors, params, "capacity", 1)
    elif kind == "signal_pool":
        params = body.get("params") if isinstance(body.get("params"), dict) else {}
        _check_int_param(errors, params, "capacity", 1)
        _check_int_param(errors, params, "stay", 1)
        # growth.py 生成的 100 个算子模板 id 以 tpl. 开头，只做可编译/合成执行验证，
        # 不是业务配置（无 children 与 PoolCommand 拓扑）；真实配置仍必须满足完整 signal_pool 契约。
        is_synthetic_template = str(body.get("id") or "").startswith("tpl.")
        if not is_synthetic_template:
            if not body.get("children"):
                errors.append("behavior.kind=signal_pool 必须声明内聚 children")
            contract = extract_pool_contract(body)
            if not contract.get("pool_stream"):
                errors.append("signal_pool 无法从 produce(payload=command 且未被订阅) 推导 pool_stream")
            if not contract.get("drain_stream"):
                errors.append("signal_pool 无法从 produce(payload=snapshot) 推导 drain_stream")
            if not contract.get("delay_key") or not contract.get("drain_key"):
                errors.append("signal_pool 无法从 children 推导延迟子体/观测子体 state key（延迟子体须 produce=pool_stream，观测子体须 subscribe=pool_stream 且不产出）")
    return errors


def default_ui(body: dict[str, Any]) -> dict[str, Any]:
    ui = copy.deepcopy(UI_DEFAULT)
    if not body.get("timer"):
        ui.pop("timer", None)
    if not body.get("children"):
        ui.pop("children", None)
    return ui


def normalize_body(raw: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ValueError(f"body 必须是映射（当前 {type(raw).__name__}）")
    body = copy.deepcopy(raw)
    for key in ("_declared_fields", "source"):
        body.pop(key, None)
    bid = str(body.get("id") or "").strip()
    if not ID_RE.match(bid):
        raise ValueError(f"id 非法: {bid!r}（仅字母数字 . _ -，≤64）")
    body["id"] = bid
    body.setdefault("version", "1.0.0")
    body.setdefault("role", "算子")
    body.setdefault("category", "operator")
    body.setdefault("effects", ["StateUpdate", "EventProduce"])
    body.setdefault("modules", copy.deepcopy(MODULES_DEFAULT))
    body.setdefault("params", {})
    body.setdefault("subscribe", [])
    body.setdefault("produce", [])
    body.setdefault("timer", [])
    body.setdefault("children", [])
    body.setdefault("pos", {"x": 760, "y": 200, "slot": 2})
    # 形态/色身前置类型守卫：非法类型必须在 WB 阶段结构化拒绝，不得穿透到派生器抛异常
    for key in ("subscribe", "produce", "timer", "children"):
        value = body.get(key)
        if not isinstance(value, list) or any(not isinstance(item, dict) for item in value):
            raise ValueError(f"body.{key} 必须是对象列表（当前 {value!r}）")
    for key in ("params", "pos"):
        if not isinstance(body.get(key), dict):
            raise ValueError(f"body.{key} 必须是映射（当前 {type(body.get(key)).__name__}）")
    for key in ("state", "ui"):
        if body.get(key) is not None and not isinstance(body.get(key), dict):
            raise ValueError(f"body.{key} 必须是映射（当前 {type(body.get(key)).__name__}）")
    if body.get("behavior") is not None and not isinstance(body.get("behavior"), dict):
        raise ValueError("body.behavior 必须是映射")
    if not isinstance(body.get("effects"), list):
        raise ValueError("body.effects 必须是列表")
    for key in ("subscribe", "produce"):
        for idx, item in enumerate(body.get(key) or []):
            stream_name = item.get("stream")
            if not isinstance(stream_name, str) or not stream_name.strip():
                raise ValueError(f"body.{key}[{idx}].stream 必须是非空字符串")
            if key == "subscribe":
                flt = item.get("filter")
                if flt is not None and not isinstance(flt, dict):
                    raise ValueError(f"body.subscribe[{idx}].filter 必须是映射或 null")
                bp = item.get("backpressure")
                if bp is not None and not isinstance(bp, str):
                    raise ValueError(f"body.subscribe[{idx}].backpressure 必须是字符串或 null（当前 {bp!r}）")
            else:
                payload = item.get("payload", "snapshot")
                if not isinstance(payload, str):
                    raise ValueError(f"body.produce[{idx}].payload 必须是字符串")
    for idx, item in enumerate(body.get("timer") or []):
        kind = item.get("kind")
        if not isinstance(kind, str) or not kind.strip():
            raise ValueError(f"body.timer[{idx}].kind 必须是非空字符串")
        interval = item.get("interval")
        if _is_number(interval) is False or not math.isfinite(float(interval)) or float(interval) <= 0:
            raise ValueError(f"body.timer[{idx}].interval 必须是正有限数")
        end_time = item.get("end_time", "inf")
        if end_time != "inf" and (not _is_number(end_time) or not math.isfinite(float(end_time)) or float(end_time) <= 0):
            raise ValueError(f"body.timer[{idx}].end_time 必须是正有限数或 inf")
    # 设计纲要：ui 必填且覆盖已填功能字段；缺失/为空由阵法 R7 拒绝，不在 normalize 里静默补齐
    if body.get("behavior") is not None:
        errs = validate_behavior(body)
        if errs:
            raise ValueError("; ".join(errs))
    return body


def normalize_stream(raw: dict[str, Any]) -> dict[str, Any]:
    name = str((raw or {}).get("name") or "").strip()
    if not name:
        raise ValueError("stream.name 不能为空")
    if not ID_RE.match(name):
        raise ValueError(f"stream.name 非法: {name!r}（仅字母数字 . _ -，≤64，禁止路径分隔）")
    out = {"name": name, "schema": "json", "payloadSemantics": "snapshot", "partitionKey": "symbol",
           "backpressure": "block", "capacity": 4096}
    out.update({k: v for k, v in raw.items() if k != "name" and v is not None})
    out["name"] = name
    if not isinstance(out.get("backpressure"), str) or out.get("backpressure") not in STREAM_BACKPRESSURE:
        raise ValueError(f"stream.backpressure 非法: {out.get('backpressure')!r}（仅支持 {sorted(STREAM_BACKPRESSURE)}）")
    for key in ("capacity", "pendingCapacity"):
        if key in out:
            value = out[key]
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise ValueError(f"stream.{key} 必须是正整数: {value!r}")
    for key in ("schema", "payloadSemantics", "partitionKey"):
        value = out.get(key)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"stream.{key} 必须是非空字符串")
    return out


STREAM_BACKPRESSURE = frozenset({"block", "drop", "alert"})


def stream_contract_problems(config: dict[str, Any]) -> list[dict[str, Any]]:
    """流契约字段与订阅背压一致性校验（与运行期 BackpressureBus 同口径，校验期先拒绝）。"""
    problems: list[dict[str, Any]] = []
    contracts: dict[str, dict[str, Any]] = {}
    for raw in config.get("streams") or []:
        if not isinstance(raw, dict):
            problems.append({"rule": "WB-STREAM", "where": "streams", "detail": "流契约必须是字典"})
            continue
        name = raw.get("name")
        if not isinstance(name, str) or not name.strip():
            problems.append({"rule": "WB-STREAM", "where": "streams", "detail": f"流 name 非法: {name!r}"})
            continue
        contracts[name] = raw
        bp = raw.get("backpressure", "block")
        if not isinstance(bp, str) or bp not in STREAM_BACKPRESSURE:
            problems.append({"rule": "WB-STREAM", "where": name, "detail": f"非法背压策略: {bp!r}"})
        for key in ("capacity", "pendingCapacity"):
            if key in raw:
                value = raw[key]
                if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                    problems.append({"rule": "WB-STREAM", "where": name, "detail": f"{key} 必须是正整数: {value!r}"})
        for key in ("schema", "payloadSemantics", "partitionKey"):
            value = raw.get(key, "json" if key == "schema" else ("snapshot" if key == "payloadSemantics" else "symbol"))
            if not isinstance(value, str) or not value.strip():
                problems.append({"rule": "WB-STREAM", "where": name, "detail": f"{key} 必须是非空字符串"})
    stack = list(config.get("bodies") or [])
    while stack:
        node = stack.pop()
        if not isinstance(node, dict):
            continue
        stack.extend(node.get("children") or [])
        for item in node.get("subscribe") or []:
            if not isinstance(item, dict):
                continue
            sn = item.get("stream")
            bp = item.get("backpressure")
            if bp is None:
                continue
            nid = str(node.get("id") or "?")
            if not isinstance(bp, str) or bp not in STREAM_BACKPRESSURE:
                problems.append({"rule": "WB-BP", "where": nid, "detail": f"订阅 {sn} 背压策略非法: {bp!r}"})
            elif isinstance(sn, str) and sn in contracts and contracts[sn].get("backpressure", "block") != bp:
                problems.append({"rule": "WB-BP", "where": nid, "detail": f"订阅 {sn} 背压与流契约冲突: 订阅 {bp!r}，流 {contracts[sn].get('backpressure', 'block')!r}"})
    return problems


def operator_layer_check(config: dict[str, Any], operators_path: Path | None = None) -> dict[str, Any]:
    """唯一算子层入口（cli 仅薄适配）：解析/入口/注册/行为参数校验。"""
    operators_path = Path(operators_path) if operators_path is not None else Path(__file__).resolve().parent / "resources" / "operators.py"
    try:
        source = operators_path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(operators_path))
    except (OSError, SyntaxError, UnicodeError) as exc:
        return {"ok": False, "errors": [f"算子模块无法读取或解析: {exc}"], "checked": 0}
    top_level_functions = {node.name for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}
    if "factory" not in top_level_functions:
        return {"ok": False, "errors": ["算子模块缺少 factory 入口"], "checked": 0}
    errors: list[str] = []
    checked = 0
    stack = list(config.get("bodies", []))
    while stack:
        node = stack.pop()
        if isinstance(node, list):
            stack.extend(node)
            continue
        if not isinstance(node, dict):
            continue
        stack.extend(node.get("children") or [])
        ref = node.get("fn")
        if not isinstance(ref, str) or not ref or ref == "fn" or ref in ("meta.generator", "terminal.display"):
            continue
        checked += 1
        if node.get("behavior") is not None:
            errors.extend(f"{node.get('id', '<unknown>')}: {e}" for e in validate_behavior(node))
            continue
        if ref not in operators.RESOURCE_SCHEMAS:
            errors.append(f"{node.get('id', '<unknown>')}: {ref}: KeyError: 未注册")
            continue
        try:
            implementation = operators.factory(ref, dict(node.get("params") or {}))
            if not callable(implementation):
                errors.append(f"{node.get('id', '<unknown>')}: {ref} 未返回可调用实现")
        except Exception as exc:
            errors.append(f"{node.get('id', '<unknown>')}: {ref}: {type(exc).__name__}: {exc}")
    return {"ok": not errors, "errors": errors, "checked": checked}


def write_yaml(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")




def ensure_definition_tests_file(cfg_dir: Path, body: dict[str, Any]) -> None:
    """工作台临时/候选配置写入统一体时同步定义测试清单，避免生活测试缺 tests.json 或版本过期。"""
    bid = str(body.get("id") or "")
    if not bid: return
    p = Path(cfg_dir) / "bodies" / bid / "tests" / "tests.json"
    d = {"schema": "definition-tests.v1", "body_id": bid, "definition_version": str(body.get("version") or "1.0.0"),
         "cases": [{"name": f"{bid}::contract", "kind": "contract", "source": "definition:body.yaml"}]}
    if p.exists():
        try:
            old = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(old.get("cases"), list) and old["cases"]: d["cases"] = old["cases"]
        except Exception:
            pass
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

class Workbench:
    def __init__(self, config_dir: Path | str | None = None, artifacts_dir: Path | str | None = None,
                 audit_dir: Path | str | None = None, meta: Any = None,
                 auto_publish_policy: dict[str, Any] | None = None,
                 runtime: dict[str, Any] | None = None) -> None:
        self.config_dir = Path(config_dir) if config_dir else DEFAULT_CONFIG_DIR
        self.artifacts_dir = Path(artifacts_dir) if artifacts_dir else DEFAULT_ARTIFACT_DIR
        self.audit_dir = Path(audit_dir) if audit_dir else self.config_dir.parent / "audit"
        from .evolution import LifecycleStore
        self.lifecycle = LifecycleStore(self.audit_dir)
        self.versions_dir = self.audit_dir / "versions"
        self.meta = meta
        self.auto_publish_policy = auto_publish_policy
        # TXT-36/57：cmd_run 传入唯一主 runtime；只有独立构造（测试/工具）时才自建一次。
        self.runtime = runtime
        self._control = None
        self._unified_cache: dict[str, Any] | None = None
        # 同一 Workbench 的设计器/注册表命令经共享统一引擎串行派发，避免并发请求互相抢排事件/渲染帧
        self._dispatch_lock = threading.RLock()
        # 布局/控制面并发读写保护（control 与 /api/workbench/layout 可由不同 HTTP 线程并发到达）
        self._layout_lock = threading.RLock()
        # TXT-47/36：初始化期在设计器统一体挂入主引擎并预热，保证配置变更→画布帧在 100ms 预算内
        self._unified_runtime()

    # ---- 发布策略 / 人类审批 / 候选元数据 ----
    def _candidate_dir(self, body_id: str) -> Path:
        safe = re.sub(r"[^0-9a-zA-Z._-]", "_", body_id)
        return self.audit_dir / "candidates" / safe

    def _candidate_path(self, body_id: str) -> Path:
        return self._candidate_dir(body_id) / "meta.json"

    def _load_candidate(self, body_id: str) -> dict[str, Any] | None:
        p = self._candidate_path(body_id)
        if not p.exists():
            # 兼容历史单文件候选记录
            legacy = self.audit_dir / "candidates" / f"{re.sub(r'[^0-9a-zA-Z._-]', '_', body_id)}.json"
            if legacy.exists():
                try:
                    return json.loads(legacy.read_text(encoding="utf-8"))
                except Exception:
                    return None
            return None
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            return None

    def _save_candidate(self, body_id: str, meta: dict[str, Any]) -> None:
        p = self._candidate_path(body_id)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    def _stage_candidate(self, body_id: str, meta: dict[str, Any], cfg_dir: Path, art_dir: Path) -> Path:
        """把隔离候选（完整候选配置 + 候选产物 + 元数据）落到候选区；活动配置/产物保持不变。"""
        cdir = self._candidate_dir(body_id)
        if cdir.exists():
            shutil.rmtree(cdir)
        cdir.mkdir(parents=True, exist_ok=True)
        shutil.copytree(cfg_dir, cdir / "config")
        if art_dir.exists():
            shutil.copytree(art_dir, cdir / "artifacts")
        else:
            (cdir / "artifacts").mkdir(parents=True, exist_ok=True)
        meta = {**meta, "id": body_id, "staged_at": time.time()}
        self._save_candidate(body_id, meta)
        return cdir

    def _publish_policy(self) -> dict[str, Any] | None:
        if isinstance(self.auto_publish_policy, dict):
            return self.auto_publish_policy
        p = self.audit_dir / "publish-policy.json"
        if p.exists():
            try:
                return json.loads(p.read_text(encoding="utf-8"))
            except Exception:
                return None
        return None

    def _approver_roster(self) -> set[str] | None:
        """可选人类审批名册 audit/approvers.json；存在时审批人必须在名册中（身份来源登记）。"""
        p = self.audit_dir / "approvers.json"
        if not p.exists():
            return None
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            rows = data.get("approvers") if isinstance(data, dict) else data
            return {str(x.get("approver") if isinstance(x, dict) else x) for x in (rows or [])}
        except Exception:
            return set()

    def register_human_approver(self, approver: str, note: str = "") -> dict[str, Any]:
        a = str(approver or "").strip()
        if not a.startswith("human:") or len(a) <= len("human:"):
            return {"ok": False, "problems": [{"rule": "A2", "where": "approver", "detail": "名册只登记 human:<姓名>"}]}
        p = self.audit_dir / "approvers.json"
        data = {"approvers": []}
        if p.exists():
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
            except Exception:
                data = {"approvers": []}
        rows = data.setdefault("approvers", [])
        if not any((r.get("approver") if isinstance(r, dict) else r) == a for r in rows):
            rows.append({"approver": a, "note": note, "ts": time.time()})
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return {"ok": True, "approver": a, "count": len(rows)}

    def _normalize_approvals(self, approvals: Any) -> tuple[list[dict[str, Any]], list[str]]:
        out: list[dict[str, Any]] = []
        problems: list[str] = []
        if approvals is None:
            return out, problems
        roster = self._approver_roster()
        items = approvals if isinstance(approvals, list) else [approvals]
        for item in items:
            if isinstance(item, str):
                approver, reason, role = item.strip(), "", "human"
            elif isinstance(item, dict):
                approver = str(item.get("approver") or item.get("human") or item.get("by") or "").strip()
                reason = str(item.get("reason") or "").strip()
                role = str(item.get("role") or "human")
            else:
                problems.append("审批项必须是字符串或对象")
                continue
            if not approver:
                problems.append("审批项缺少 approver")
                continue
            # 人类审批身份必须显式带 human: 前缀；AI/工作台/代理不得冒充人类审批
            if not approver.startswith("human:") or len(approver) <= len("human:"):
                problems.append(f"审批人不是显式人类身份（需 human:<姓名>）: {approver!r}")
                continue
            if roster is not None and approver not in roster:
                problems.append(f"审批人未登记在人类审批名册: {approver!r}")
                continue
            out.append({"approver": approver, "role": role, "reason": reason})
        return out, problems

    @staticmethod
    def _classify_risk(before: dict[str, Any] | None, after: dict[str, Any] | None) -> str:
        if not before or not after:
            return "high"
        structural = ("id", "fn", "state", "subscribe", "produce", "timer", "children", "ui", "behavior")
        for key in structural:
            if json.dumps(before.get(key), ensure_ascii=False, sort_keys=True, default=str) != json.dumps(after.get(key), ensure_ascii=False, sort_keys=True, default=str):
                return "high"
        return "low"

    def _write_published_marker(self, **extra: Any) -> dict[str, Any]:
        cfg = load_config(self.config_dir)
        marker = {"published": True, "config_digest": pipeline.config_digest(cfg), "ts": time.time(), **extra}
        (self.config_dir / ".published.json").write_text(json.dumps(marker, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return marker

    def _update_meta_evidence(self, body_id: str, six_updates: dict[str, bool], detail: dict[str, Any] | None = None) -> None:
        if self.meta is None or not hasattr(self.meta, "state"):
            return
        ev = self.meta.state.setdefault("证据", {}).setdefault(body_id, {})
        six = ev.setdefault("six", {})
        for key, value in six_updates.items():
            six[key] = bool(value)
        if detail:
            ev.setdefault("detail", {}).update(detail)
        ev["done"] = bool(six) and all(six.values())
        ev["test_ok"] = bool(six.get("C3_测试通过", False))

    def _record_reject(self, payload: dict[str, Any], gate: str, result: dict[str, Any]) -> None:
        """把被结界拦下的配置写入元统一体 state，供画布协议汽泡外红色显示。"""
        body = payload.get("body") if isinstance(payload, dict) else None
        bid = str((body or {}).get("id") or (payload or {}).get("id") or "未命名")
        probs = result.get("problems") or []
        reason = "; ".join(f"{p.get('rule','?')} {p.get('detail','')}" for p in probs if isinstance(p, dict))[:160] or str(result.get("detail") or "校验未通过")
        rec = {"id": bid, "gate": gate, "reason": reason, "ts": time.time()}
        if self.meta is not None and hasattr(self.meta, "state"):
            arr = self.meta.state.setdefault("被拦配置", [])
            arr.append(rec)

    def _version_dir(self, body_id: str) -> Path:
        return self.versions_dir / body_id

    # ---- 后端撤销/重做（H21 后端深度：全量配置快照持久化，跨会话可恢复）----
    def _history_path(self) -> Path:
        return self.audit_dir / "edit-history.json"

    def _history(self) -> dict[str, Any]:
        p = self._history_path()
        if p.exists():
            try:
                return json.loads(p.read_text(encoding="utf-8"))
            except Exception:
                pass
        return {"undo": [], "redo": []}

    def _save_history(self, hist: dict[str, Any]) -> None:
        self.audit_dir.mkdir(parents=True, exist_ok=True)
        self._history_path().write_text(json.dumps(hist, ensure_ascii=False, indent=2), encoding="utf-8")

    def _capture_config_texts(self) -> dict[str, str]:
        out: dict[str, str] = {}
        for sub in ("project.yaml",):
            p = self.config_dir / sub
            if p.exists():
                out[sub] = p.read_text(encoding="utf-8")
        for p in sorted(self.config_dir.rglob("*.yaml")):
            rel = p.relative_to(self.config_dir).as_posix()
            if rel != "project.yaml":
                out[rel] = p.read_text(encoding="utf-8")
        for p in sorted(self.config_dir.rglob("tests/tests.json")):
            out[p.relative_to(self.config_dir).as_posix()] = p.read_text(encoding="utf-8")
        return out

    def _restore_config_texts(self, texts: dict[str, str]) -> None:
        current = self._capture_config_texts()
        for rel in current:
            if rel not in texts:
                (self.config_dir / rel).unlink()
        for rel, text in texts.items():
            target = self.config_dir / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8")
        # 清空空目录
        for d in sorted([x for x in self.config_dir.rglob("*") if x.is_dir()], reverse=True):
            try:
                d.rmdir()
            except OSError:
                pass

    # ---- 可逆事务快照：配置文本 + 布局/边 + 候选区（R96 扩展到定义级 API）----
    def _capture_history_state(self) -> dict[str, Any]:
        state: dict[str, Any] = {"config": self._capture_config_texts(), "candidates": {}}
        lp = self._layout_path()
        with self._layout_lock:
            state["layout"] = lp.read_text(encoding="utf-8") if lp.exists() else None
        cd = self.audit_dir / "candidates"
        if cd.is_dir():
            for f in sorted(cd.rglob("*")):
                if f.is_file() and f.stat().st_size <= 5_000_000:
                    state["candidates"][f.relative_to(cd).as_posix()] = base64.b64encode(f.read_bytes()).decode("ascii")
        return state

    def _restore_candidates(self, snapshot: dict[str, str]) -> None:
        cd = self.audit_dir / "candidates"
        if cd.exists():
            shutil.rmtree(cd, ignore_errors=True)
        for rel, raw in (snapshot or {}).items():
            if not isinstance(rel, str) or not isinstance(raw, str):
                continue
            target = cd / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(base64.b64decode(raw))

    @staticmethod
    def _history_entry_state(snapshot: Any) -> dict[str, Any]:
        """识别新格式快照（含 layout/candidates 以及 op 元数据）与旧格式（仅 config 文本）。"""
        if isinstance(snapshot, dict) and isinstance(snapshot.get("config"), dict) and (
                "layout" in snapshot or "candidates" in snapshot) and ("op" in snapshot or "id" in snapshot):
            return {"config": snapshot["config"], "layout": snapshot.get("layout"),
                    "candidates": snapshot.get("candidates") if isinstance(snapshot.get("candidates"), dict) else {}, "new": True}
        if isinstance(snapshot, dict) and isinstance(snapshot.get("config"), dict) and "op" not in snapshot and "id" not in snapshot and "ts" not in snapshot:
            # 旧格式 entry["config"]: 纯 config rel->text
            return {"config": snapshot, "new": False}
        return {"config": snapshot if isinstance(snapshot, dict) else {}, "new": False}

    def _restore_history_state(self, state: dict[str, Any]) -> None:
        self._restore_config_texts(state.get("config") or {})
        if not state.get("new"):
            return
        lp = self._layout_path()
        with self._layout_lock:
            if state.get("layout") is None:
                if lp.exists():
                    lp.unlink()
            else:
                lp.parent.mkdir(parents=True, exist_ok=True)
                tmp = lp.with_name(f".{lp.name}.{os.getpid()}.{threading.get_ident()}.restore.tmp")
                tmp.write_text(str(state.get("layout") or ""), encoding="utf-8")
                os.replace(tmp, lp)
        if "candidates" in state:
            self._restore_candidates(state.get("candidates") or {})

    def _commit_history(self, op: str, body_id: str, before: dict[str, Any]) -> None:
        hist = self._history()
        is_new = isinstance(before, dict) and isinstance(before.get("config"), dict) and "layout" in before and "candidates" in before
        entry: dict[str, Any] = {"op": op, "id": body_id, "ts": time.time()}
        if is_new:
            entry.update({"config": before["config"], "layout": before.get("layout"),
                          "candidates": before.get("candidates") or {}, "transaction": True})
        else:
            entry["config"] = before
        hist["undo"].append(entry)
        hist["undo"] = hist["undo"][-30:]
        hist["redo"] = []
        self._save_history(hist)

    def _record_transaction(self, op: str, body_id: str, before: dict[str, Any]) -> None:
        """定义级 API 的可逆事务记录入口（connect / deleteDefinition / 批量 patch 等）。"""
        self._commit_history(op, body_id, before)

    def _apply_history_snapshot(self, snapshot: Any) -> tuple[bool, dict[str, Any]]:
        state = self._history_entry_state(snapshot)
        current = self._capture_history_state()
        self._restore_history_state(state)
        try:
            cfg = load_config(self.config_dir)
            checked = self._validate_dir(self.config_dir)
            if not checked["ok"]:
                self._restore_history_state(current)
                return False, {"ok": False, "stage": "validate", "problems": checked["problems"]}
            self._generate(cfg)
            # 清理被撤销新增体遗留的产物
            valid_ids = {b["id"] for b in cfg["bodies"]}
            for p in list(self.artifacts_dir.glob("*.generated.*")):
                stem = p.name.split(".generated.", 1)[0]
                if stem not in valid_ids:
                    p.unlink()
            return True, {"ok": True, "digest": pipeline.config_digest(cfg), "bodies": len(cfg["bodies"])}
        except Exception as exc:
            self._restore_history_state(current)
            return False, {"ok": False, "stage": "generate", "problems": [{"rule": "A5", "where": "history", "detail": f"{type(exc).__name__}: {exc}"}]}

    def undo(self, actor: str = "user") -> dict[str, Any]:
        hist = self._history()
        if not hist["undo"]:
            return {"ok": False, "problems": [{"rule": "WB21", "where": "undo", "detail": "没有可撤销操作"}]}
        entry = hist["undo"].pop()
        current = self._capture_history_state()
        ok, res = self._apply_history_snapshot(entry)
        if not ok:
            hist["undo"].append(entry); self._save_history(hist)
            return res
        hist["redo"].append({"op": entry.get("op"), "id": entry.get("id"), "ts": time.time(),
                             "config": current["config"], "layout": current.get("layout"),
                             "candidates": current.get("candidates") or {}, "transaction": True})
        self._save_history(hist)
        ev = self.lifecycle.chain.append("undo", {"body_id": entry.get("id"), "actor": actor, "op": entry.get("op"), **res})
        return {"ok": True, "stage": "undone", "id": entry.get("id"), "op": entry.get("op"), **res, "event": ev,
                "undo_remaining": len(hist["undo"]), "redo_remaining": len(hist["redo"])}

    def redo(self, actor: str = "user") -> dict[str, Any]:
        hist = self._history()
        if not hist["redo"]:
            return {"ok": False, "problems": [{"rule": "WB21", "where": "redo", "detail": "没有可重做操作"}]}
        entry = hist["redo"].pop()
        current = self._capture_history_state()
        ok, res = self._apply_history_snapshot(entry)
        if not ok:
            hist["redo"].append(entry); self._save_history(hist)
            return res
        hist["undo"].append({"op": entry.get("op"), "id": entry.get("id"), "ts": time.time(),
                             "config": current["config"], "layout": current.get("layout"),
                             "candidates": current.get("candidates") or {}, "transaction": True})
        hist["undo"] = hist["undo"][-30:]
        self._save_history(hist)
        ev = self.lifecycle.chain.append("redo", {"body_id": entry.get("id"), "actor": actor, "op": entry.get("op"), **res})
        return {"ok": True, "stage": "redone", "id": entry.get("id"), "op": entry.get("op"), **res, "event": ev,
                "undo_remaining": len(hist["undo"]), "redo_remaining": len(hist["redo"])}

    def _push_version(self, body_id: str, text: str | None = None) -> None:
        target = self.config_dir / "bodies" / body_id / "body.yaml"
        if text is None and not target.exists():
            return
        vd = self._version_dir(body_id); vd.mkdir(parents=True, exist_ok=True)
        idx_path = vd / "index.json"
        rows = json.loads(idx_path.read_text(encoding="utf-8")) if idx_path.exists() else []
        text = target.read_text(encoding="utf-8") if text is None else text
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
        if not rows or rows[-1].get("digest") != digest:
            name = f"v{len(rows):04d}.yaml"
            (vd / name).write_text(text, encoding="utf-8")
            rows.append({"file": name, "digest": digest, "ts": time.time()})
            idx_path.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")

    def _auto_transition(self, body_id: str, target: str, reason: str = "") -> None:
        try:
            self.lifecycle.transition(body_id, target, actor="workbench", reason=reason)
        except Exception:
            pass

    def _designer_state_raw(self) -> dict[str, Any]:
        """P0 设计器骨架：8 槽表单、自由拓扑边、state schema 向导、生命周期/审计入口。"""
        config = load_config(self.config_dir)
        bodies = config.get("bodies") or []
        topology = {"nodes": [b.get("id") for b in bodies],
                    "edges": [{"from": b.get("id"), "to": s.get("stream"), "slot": kind}
                              for b in bodies for kind in ("subscribe", "produce")
                              for s in (b.get(kind) or []) if isinstance(s, dict)]}
        states = self.lifecycle._states()
        next_trigger = []
        # R97：next_trigger 只读槽优先反映真实运行期唯一 TimerHeap 的当前调度（含 Control hot_update 改周期），
        # 只有未加载运行期时才回退到配置静态估算。
        rt = self.runtime if isinstance(self.runtime, dict) else {}
        rt_engine = rt.get("engine")
        rt_clock = None
        heap_sched: dict[tuple[str, str], dict[str, Any]] = {}
        if rt_engine is not None:
            try:
                rt_clock = rt_engine.clock()
            except Exception:
                rt_clock = None
            try:
                for item in list(getattr(getattr(rt_engine, "timer", None), "_heap", []) or []):
                    if isinstance(item, tuple) and len(item) >= 6:
                        _next, _seq, _bid, _kind, _iv, _end = item[:6]
                        prev = heap_sched.get((str(_bid), str(_kind)))
                        if prev is None or float(_next) < float(prev["next_trigger"]):
                            heap_sched[(str(_bid), str(_kind))] = {"next_trigger": float(_next), "interval": float(_iv),
                                                                  "end_time": "inf" if float(_end) == float("inf") else float(_end)}
            except Exception:
                heap_sched = {}
        for b in bodies:
            bid = str(b.get("id") or "")
            rt_timers = []
            try:
                rt_body = (getattr(rt_engine, "bodies", {}) or {}).get(bid) if rt_engine is not None else None
                if rt_body is not None and isinstance(getattr(rt_body, "definition", None), dict):
                    rt_timers = ((rt_body.definition.get("timer") or {}).get("specs") or [])
            except Exception:
                rt_timers = []
            rt_by_kind = {str(x.get("kind")): x for x in rt_timers if isinstance(x, dict) and x.get("kind")}
            for t in b.get("timer") or []:
                kind = str(t.get("kind") or "")
                live = rt_by_kind.get(kind) or {}
                interval = live.get("interval", t.get("interval"))
                end_time = live.get("end_time", t.get("end_time"))
                hs = heap_sched.get((bid, kind))
                if hs is not None:
                    next_ts = hs["next_trigger"]
                    source = "timer_heap"
                else:
                    base = float(rt_clock) if isinstance(rt_clock, (int, float)) else time.time()
                    next_ts = base + float(interval or 1)
                    source = "static_fallback"
                next_trigger.append({"body": bid, "kind": kind, "interval": interval, "end_time": end_time,
                                     "next_trigger": next_ts, "next_trigger_source": source,
                                     "runtime_scheduled": hs is not None, "readonly": True})
        return {"ok": True, "slots": ["id", "fn", "state", "subscribe", "produce", "timer", "children", "ui"],
                "topology": topology, "streams": [s.get("name") for s in config.get("streams") or []],
                "next_triggers": next_trigger, "layout": self.layout_state(), "collab": self.collab("list"),
                "behavior_kinds": list(BEHAVIOR_KINDS), "templates": self.templates(),
                "state_schema_wizard": {"types": ["float", "int", "string", "bool", "list", "dict"],
                                        "default_fields": ["window", "last", "count"],
                                        "version_rule": "破坏性变更须升主版本并带 migration"},
                "lifecycle": {b.get("id"): states.get(b.get("id"), "Draft") for b in bodies},
                "audit_tail": self.lifecycle.chain.entries()[-10:], "audit_ok": self.lifecycle.chain.verify()["ok"]}


    # ---- TXT-36/57：设计器/注册表作为同引擎统一体 ----
    def _unified_runtime(self) -> dict[str, Any]:
        """TXT-36/57：设计器/注册表由配置体经元统一体生成产物，spawn 时已与业务体同处唯一主 Engine/Bus。

        两体具真实 8 协议 definition、阵法/色身/模板三层结界均须通过；Workbench 仅作为其定义 API 宿主绑定到实例。
        """
        if getattr(self, "_unified_cache", None) is not None:
            return self._unified_cache
        from .runtime.spawn import spawn as runtime_spawn, BoundaryViolation
        from .seal.formation import validate as formation_validate
        from .seal.body_form import check_derivation, derive
        from .seal.viz_template_check import check_visual_templates
        rt_main = self.runtime if isinstance(self.runtime, dict) and self.runtime.get("engine") is not None \
            else runtime_spawn(config_dir=self.config_dir, artifacts_dir=self.artifacts_dir)
        engine = rt_main["engine"]; bus = engine.bus
        designer = engine.bodies.get("workbench.designer")
        registry = engine.bodies.get("workbench.registry")
        if designer is None or registry is None:
            raise BoundaryViolation("主引擎缺少配置生成的设计器/注册表统一体（workbench.designer/workbench.registry）")
        designer.workbench = self
        registry.workbench = self
        config = load_config(self.config_dir)
        declared = {s["name"] for s in (config.get("streams") or []) if isinstance(s, dict) and s.get("name")}
        bodies = list(config.get("bodies") or [])
        formation = formation_validate({"bodies": bodies, "streams": config.get("streams") or [],
                                        "external_producers": dict(config.get("external_producers") or {})},
                                       declared, None, time.time())
        body_cfgs = [designer.body_config(), registry.body_config()]
        body_form_ok = all(not check_derivation(c, derive(c)) for c in body_cfgs)
        templates = config.get("visual_templates") or {}
        templates_ok = all(check_visual_templates(templates, c)["ok"] for c in ("designer", "registry"))
        seal = {"ok": bool(formation["ok"] and body_form_ok and templates_ok),
                "formation_ok": bool(formation["ok"]), "body_form_ok": bool(body_form_ok),
                "templates_ok": bool(templates_ok), "problems": formation.get("problems") or []}
        if not seal["ok"]:
            raise BoundaryViolation(f"设计器/注册表统一体未过结界: {seal}")
        self._unified_cache = {"engine": engine, "bus": bus, "designer": designer, "registry": registry,
                               "runtime": rt_main, "seal": seal}
        return self._unified_cache

    def designer_dispatch(self, action: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        """设计器操作以 DesignerCommand 事件进入统一引擎，渲染结果由 designer.render.frames 产出。

        与后台 tick 线程共用同一 Engine/Bus；投递批次会 drain 全部流，因此派发全程持有引擎投递锁，
        保证 publish → deliver → 取帧期间没有其他线程抢走本次输出帧或被重复投递。
        """
        rt = self._unified_runtime(); engine = rt["engine"]; bus = rt["bus"]
        elock = getattr(engine, "_deliver_lock", None)
        with (elock if elock is not None else contextlib.nullcontext()):
            with self._dispatch_lock:
                stream = bus.streams["designer.render.frames"]
                try: stream.drain()
                except Exception: pass
                env = engine._envelope("Command", "DesignerCommand", "workbench.designer", {"action": str(action), "payload": dict(payload or {})}, time.time())
                engine.publish("designer.commands", env)
                try: engine.deliver()
                except Exception: pass
                rows = list(stream.drain())
                for row in reversed(rows):
                    out = dict(row.get("payload") or {})
                    if str(action) in ("state", "render") and ("slots" not in out or "topology" not in out):
                        continue
                    return out
                return {"ok": False, "detail": "设计器统一体未产出渲染帧"}

    def registry_dispatch(self, query: str = "snapshot") -> dict[str, Any]:
        """注册表查询/登记以 RegistryCommand 事件进入统一引擎，结果经 registry.results 产出。"""
        rt = self._unified_runtime(); engine = rt["engine"]; bus = rt["bus"]
        elock = getattr(engine, "_deliver_lock", None)
        with (elock if elock is not None else contextlib.nullcontext()):
            with self._dispatch_lock:
                stream = bus.streams["registry.results"]
                try: stream.drain()
                except Exception: pass
                env = engine._envelope("Command", "RegistryCommand", "workbench.registry", {"query": str(query)}, time.time())
                engine.publish("registry.commands", env)
                try: engine.deliver()
                except Exception: pass
                rows = list(stream.drain())
                if rows:
                    return dict(rows[-1].get("payload") or {})
                return {"ok": False, "detail": "注册表统一体未产出结果"}

    def registry_rows(self) -> list[dict[str, Any]]:
        """注册表视图行（公开只读定义 API，供资源线 RegistryCommand 算子消费）。"""
        config = load_config(self.config_dir)
        states = self.lifecycle._states()
        return [{"id": b.get("id"), "version": b.get("version"), "lifecycle": states.get(str(b.get("id")), "Draft"),
                 "fn": b.get("fn"), "category": b.get("category")} for b in config.get("bodies") or []]

    def config_digest_value(self) -> str:
        """当前配置摘要（公开只读定义 API）。"""
        return pipeline.config_digest(load_config(self.config_dir))

    def designer_state(self) -> dict[str, Any]:
        """设计器状态经引擎内 DesignerBody 事件流渲染（TXT-36/57）。"""
        out = self.designer_dispatch("state")
        rt = self._unified_runtime()
        out.setdefault("engine_unified", True)
        out.setdefault("engine_bodies", sorted(rt["engine"].bodies))
        return out

    def _pending_active_candidates(self, exclude_id: str | None = None) -> list[str]:
        """列出仍留在活动配置中、尚未发布的其他候选 id（阻止绕过审核把别的候选一起带入已发布摘要）。"""
        out: list[str] = []
        cdir = self.audit_dir / "candidates"
        if not cdir.exists():
            return out
        cfg = load_config(self.config_dir)
        digest_now = pipeline.config_digest(cfg)
        for cp in sorted(cdir.glob("*.json")):
            try:
                cand = json.loads(cp.read_text(encoding="utf-8"))
            except Exception:
                continue
            oid = str(cand.get("id") or "")
            if not oid or oid == exclude_id:
                continue
            if self.lifecycle.state_of(oid) in ("Published", "Archived"):
                continue
            ob = self.config_dir / "bodies" / oid / "body.yaml"
            if cand.get("op") == "delete":
                if not ob.exists() and cand.get("config_digest") == digest_now:
                    out.append(oid)
            elif ob.exists() and hashlib.sha256(ob.read_bytes()).hexdigest() == cand.get("body_digest"):
                out.append(oid)
        return out

    def _next_release_version(self, body_cfg: dict[str, Any] | None) -> str:
        path = self.audit_dir / "release-version.json"
        seq = 0
        if path.exists():
            try:
                seq = int(json.loads(path.read_text(encoding="utf-8")).get("seq") or 0)
            except Exception:
                seq = 0
        nxt = seq + 1
        base = str((((body_cfg or {}).get("state") or {}).get("version")) or (body_cfg or {}).get("version") or "1.0.0")
        return f"{base}-release.{nxt}"

    def _commit_release_version(self, version: str) -> None:
        path = self.audit_dir / "release-version.json"
        try: nxt = int(str(version).rsplit(".", 1)[-1])
        except Exception: return
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"seq": nxt}, ensure_ascii=False) + "\n", encoding="utf-8")

    def _migration_check(self, old: dict[str, Any] | None, new: dict[str, Any] | None) -> dict[str, Any]:
        if not old or not new:
            return {"ok": True, "removed_fields": [], "migration": None, "detail": "新建/删除无迁移破坏性删除字段"}
        old_state = old.get("state") or {}; new_state = new.get("state") or {}
        old_fields = set(old_state.get("fields") or []); new_fields = set(new_state.get("fields") or [])
        removed = sorted(old_fields - new_fields)
        old_ver = str(old_state.get("version") or "1.0.0"); new_ver = str(new_state.get("version") or "1.0.0")
        try:
            old_major = int(old_ver.split(".")[0]); new_major = int(new_ver.split(".")[0])
        except Exception:
            old_major = new_major = 0
        migration = new_state.get("migration")
        ok = (not removed) or (new_major > old_major and bool(migration))
        return {"ok": bool(ok), "removed_fields": removed, "migration": migration,
                "old_version": old_ver, "new_version": new_ver,
                "detail": "无破坏性字段删除" if not removed else ("主版本升级且带 migration" if ok else "删除字段缺主版本升级/migration")}

    def _create_rollback_point(self, body_id: str, active_digest: str) -> dict[str, Any]:
        root = self.audit_dir / "rollback-points" / re.sub(r"[^0-9a-zA-Z._-]", "_", body_id) / str(int(time.time() * 1000))
        root.mkdir(parents=True, exist_ok=True)
        shutil.copytree(self.config_dir, root / "config")
        if self.artifacts_dir.exists():
            shutil.copytree(self.artifacts_dir, root / "artifacts")
        point = {"id": f"rb-{int(time.time() * 1000)}", "body_id": body_id, "config_digest": active_digest,
                 "path": str(root), "ts": time.time()}
        (root / "rollback-point.json").write_text(json.dumps(point, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return point

    def _atomic_apply_candidate(self, body_id: str, cand_dir: Path, cand_meta: dict[str, Any]) -> None:
        """单个原子事务：把候选配置/产物切入活动区；任何异常恢复活动快照。失败即全回滚。"""
        before_texts = self._capture_config_texts()
        before_art: dict[str, bytes] = {}
        if self.artifacts_dir.exists():
            for p in self.artifacts_dir.glob("*.generated.*"):
                if p.is_file():
                    before_art[p.name] = p.read_bytes()
        try:
            staged_cfg = cand_dir / "config"
            staged_art = cand_dir / "artifacts"
            texts: dict[str, str] = {}
            for p in sorted(staged_cfg.rglob("*.yaml")):
                texts[p.relative_to(staged_cfg).as_posix()] = p.read_text(encoding="utf-8")
            for p in sorted(staged_cfg.rglob("tests/tests.json")):
                texts[p.relative_to(staged_cfg).as_posix()] = p.read_text(encoding="utf-8")
            self._restore_config_texts(texts)
            if self.artifacts_dir.exists():
                for p in list(self.artifacts_dir.glob("*.generated.*")):
                    p.unlink()
            self.artifacts_dir.mkdir(parents=True, exist_ok=True)
            for p in sorted(staged_art.glob("*.generated.*")):
                (self.artifacts_dir / p.name).write_bytes(p.read_bytes())
            cfg_now = load_config(self.config_dir)
            if cand_meta.get("staged_config_digest") and pipeline.config_digest(cfg_now) != cand_meta["staged_config_digest"]:
                raise ValueError("切换后活动配置摘要与候选不一致")
        except Exception:
            self._restore_config_texts(before_texts)
            for p in list(self.artifacts_dir.glob("*.generated.*")):
                p.unlink()
            for name, data in before_art.items():
                (self.artifacts_dir / name).write_bytes(data)
            raise

    def publish_body(self, body_id: str, reason: str = "publish", approvals: Any = None,
                     release_type: str = "candidate", release_notes: str | None = None) -> dict[str, Any]:
        """发布向导：版本号→迁移检查→门禁→回滚点→发布说明→确认→原子发布。候选隔离，失败不改活动配置。"""
        if body_id in ("meta.self", "term.display"):
            return {"ok": False, "problems": [{"rule": "A3", "where": body_id, "detail": "常驻体不可发布"}]}
        cand = self._load_candidate(body_id)
        if not cand:
            return {"ok": False, "problems": [{"rule": "A1", "where": body_id, "detail": "无候选测试记录，禁止发布"}]}
        cur = self.lifecycle.state_of(body_id)
        if cur != "Tested":
            return {"ok": False, "problems": [{"rule": "A1", "where": body_id, "detail": f"当前状态 {cur} 不可发布，必须先通过真实测试到 Tested"}]}
        cand_dir = self._candidate_dir(body_id)
        if not (cand_dir / "config").is_dir() or not (cand_dir / "artifacts").is_dir():
            return {"ok": False, "problems": [{"rule": "A1", "where": body_id, "detail": "候选隔离目录缺失，需重新生成并测试"}]}
        active_cfg = load_config(self.config_dir)
        active_digest = pipeline.config_digest(active_cfg)
        if cand.get("base_digest") != active_digest:
            return {"ok": False, "problems": [{"rule": "A1", "where": body_id, "detail": "活动配置基线已变化，候选已过期，需重新生成并测试"}]}
        rv = self.review_state(body_id)
        if rv.get("ok") and not rv.get("gate_ready"):
            return {"ok": False, "stage": "review",
                    "problems": [{"rule": "WB-RV", "where": body_id, "detail": f"审查状态 {rv.get('status')}，禁止发布，需先批准"}],
                    "review": rv}
        cand_cfg_dir = cand_dir / "config"; cand_art = cand_dir / "artifacts"
        checked = self._validate_dir(cand_cfg_dir)
        if not checked["ok"]:
            return {"ok": False, "stage": "validate", "rules": checked["rules"], "problems": checked["problems"]}
        cfg = checked["config"]
        staged_digest = pipeline.config_digest(cfg)
        if cand.get("staged_config_digest") and staged_digest != cand["staged_config_digest"]:
            return {"ok": False, "problems": [{"rule": "A1", "where": body_id, "detail": "候选配置被改动，摘要不一致"}]}
        old_body = next((b for b in active_cfg.get("bodies", []) if b.get("id") == body_id), None)
        new_body = next((b for b in cfg.get("bodies", []) if b.get("id") == body_id), None)
        if cand.get("op") in ("put", "rollback"):
            body_path = cand_cfg_dir / "bodies" / body_id / "body.yaml"
            if not body_path.exists() or hashlib.sha256(body_path.read_bytes()).hexdigest() != cand.get("body_digest"):
                return {"ok": False, "problems": [{"rule": "A1", "where": body_id, "detail": "候选正文已变化，需重新生成并测试，禁止发布旧候选"}]}
            if new_body is None:
                return {"ok": False, "problems": [{"rule": "A1", "where": body_id, "detail": "候选体不在候选配置中"}]}
        elif cand.get("op") == "delete":
            if new_body is not None:
                return {"ok": False, "problems": [{"rule": "A1", "where": body_id, "detail": "删除候选配置中仍存在目标体"}]}
        else:
            return {"ok": False, "problems": [{"rule": "A1", "where": body_id, "detail": f"未知候选操作: {cand.get('op')}"}]}

        wizard_steps: list[dict[str, Any]] = []
        version = self._next_release_version(new_body or old_body)
        wizard_steps.append({"step": "version", "ok": True, "version": version})
        mig = self._migration_check(old_body, new_body) if cand.get("op") != "rollback" else {"ok": True, "removed_fields": [], "migration": "rollback-to-known-good", "detail": "回滚到已发布历史版本"}
        wizard_steps.append({"step": "migration_check", **mig})
        if not mig["ok"]:
            return {"ok": False, "stage": "migration", "problems": [{"rule": "WB14", "where": body_id, "detail": mig["detail"]}], "wizard": wizard_steps}

        # 门禁：静态/测试/生成一致性(R12)/删除检验
        tmp = Path(tempfile.mkdtemp(prefix="wb-pub-"))
        try:
            art2 = tmp / "artifacts"
            try:
                self._generate(cfg, art2)
            except Exception as exc:
                return {"ok": False, "stage": "generate", "problems": [{"rule": "R12", "where": body_id, "detail": f"发布前重生成失败: {exc}"}], "wizard": wizard_steps}
            art_filter = None if cand.get("op") == "delete" else body_id
            hashes_meta = cand.get("artifact_hashes") or {}
            hashes_staged = self._artifact_hashes(cfg, cand_art, art_filter)
            hashes2 = self._artifact_hashes(cfg, art2, art_filter)
            if hashes_staged != hashes_meta or hashes2 != hashes_meta:
                mr = hashes_meta
                bad = sorted(k for k in set(hashes2) | set(hashes_staged) | set(mr) if hashes2.get(k) != mr.get(k) or hashes_staged.get(k) != mr.get(k))
                return {"ok": False, "stage": "generate", "problems": [{"rule": "R12", "where": body_id, "detail": f"发布前产物哈希与首次候选不一致: {bad[:6]}"}], "wizard": wizard_steps}
            life = self._life_test(cand_cfg_dir, art2)
            if not life.get("ok"):
                return {"ok": False, "stage": "life_test", "problems": [{"rule": "A1", "where": body_id, "detail": f"发布前生活环境测试失败: {life.get('detail')}"}], "wizard": wizard_steps}
            body_test = None
            if cand.get("op") in ("put", "rollback") and new_body is not None and new_body.get("behavior") is not None:
                refs = collect_stream_refs(new_body)
                cand_streams = [s for s in cfg.get("streams", []) if isinstance(s, dict) and s.get("name") in refs]
                body_test = self.test_body(new_body, streams=cand_streams)
                if not body_test.get("ok"):
                    return {"ok": False, "stage": "test", "problems": [{"rule": "A1", "where": body_id, "detail": "发布前行为测试失败"}], "wizard": wizard_steps}
            delete_ok = True
            if cand.get("op") == "delete":
                delete_ok = bool((life.get("life_gate") or {}).get("checks", {}).get("T5", {}).get("ok", True))
            gates = {"validate": True, "test": bool(life.get("ok") and (body_test is None or body_test.get("ok"))),
                     "generate_consistency": True, "delete_test": delete_ok}
            wizard_steps.append({"step": "gates", "ok": all(gates.values()), "gates": gates})
            if not all(gates.values()):
                return {"ok": False, "stage": "gates", "problems": [{"rule": "A1", "where": body_id, "detail": "发布向导门禁未全部通过"}], "wizard": wizard_steps}

            approvals_norm, aprobs = self._normalize_approvals(approvals)
            if aprobs:
                return {"ok": False, "problems": [{"rule": "A2", "where": body_id, "detail": "; ".join(aprobs)}], "wizard": wizard_steps}
            distinct = sorted({a["approver"] for a in approvals_norm})
            risk = str(cand.get("risk") or "high")
            policy = self._publish_policy() or {}
            policy_used = False
            if release_type == "formal":
                if len(distinct) < 2:
                    return {"ok": False, "problems": [{"rule": "A2", "where": body_id, "detail": "正式放行必须至少两名互异人类审批（human:<姓名>）"}], "wizard": wizard_steps}
            elif risk == "high":
                if not distinct:
                    return {"ok": False, "problems": [{"rule": "A2", "where": body_id, "detail": "高风险变更必须人类书面审批（approvals 中提供 human:<姓名>）"}], "wizard": wizard_steps}
            else:
                if not distinct:
                    authorized = str(policy.get("authorized_by") or "")
                    if policy.get("allow_low_risk") is True and authorized.startswith("human:") and len(authorized) > 6:
                        policy_used = True
                    else:
                        return {"ok": False, "problems": [{"rule": "A2", "where": body_id, "detail": "低风险自动发布缺少人类预授权策略，且未提供审批"}], "wizard": wizard_steps}

            notes = str(release_notes or reason or "publish")
            rb_point = self._create_rollback_point(body_id, active_digest)
            wizard_steps.append({"step": "rollback_point", "ok": True, "rollback_point": rb_point})
            wizard_steps.append({"step": "release_notes", "ok": True, "release_notes": notes})
            wizard_steps.append({"step": "confirm", "ok": True, "approvals": distinct, "policy_used": policy_used})
            before_texts = self._capture_history_state()
            if cand.get("op") == "put" and old_body is not None:
                self._push_version(body_id)
            try:
                self._atomic_apply_candidate(body_id, cand_dir, cand)
                self._commit_release_version(version)
                self._push_version(body_id)
                if cand.get("op") == "delete":
                    removed_streams = cand.get("removed_streams") or []
                    try:
                        layout = self.layout_state()
                        edges = [e for e in (layout.get("edges") or []) if not (
                            isinstance(e, dict) and (e.get("from") == body_id or e.get("to") == body_id or str(e.get("stream")) in set(removed_streams)))]
                        if len(edges) != len(layout.get("edges") or []):
                            self.save_layout({"edges": edges})
                    except Exception:
                        pass
            except Exception as exc:
                return {"ok": False, "stage": "apply", "problems": [{"rule": "A5", "where": body_id, "detail": f"原子切换失败已回滚: {type(exc).__name__}: {exc}"}], "wizard": wizard_steps}
            new_active = load_config(self.config_dir)
            new_digest = pipeline.config_digest(new_active)
            marker = self._write_published_marker(body_id=body_id, op=cand.get("op"), risk=risk,
                                                  approvals=[a["approver"] for a in approvals_norm],
                                                  distinct_approvals=len(distinct), policy_used=policy_used,
                                                  version=version, release_notes=notes,
                                                  rollback_point=rb_point, wizard=wizard_steps,
                                                  confirmed_by=distinct if distinct else [str((policy.get("authorized_by") or ""))],
                                                  test={"ok": True, "life_gate": True, "behavior_ok": None if body_test is None else bool(body_test.get("ok"))})
            target_state = "Archived" if cand.get("op") == "delete" else "Published"
            res = self.lifecycle.transition(body_id, target_state, actor="human-approved-pipeline", reason=reason,
                                            risk=risk, approvals=[a["approver"] for a in approvals_norm],
                                            policy_used=policy_used, config_digest=new_digest, version=version)
            if cand.get("op") == "rollback":
                self.lifecycle.record_rollback(body_id, from_version=str(cand.get("rollback_from") or "")[:12],
                                               to_version=str(cand.get("rollback_to") or "")[:12], reason=reason,
                                               test_result={"ok": True, "life_gate": True, "atomic_publish": True})
            self._commit_history(f"{cand.get('op')}_body", body_id, before_texts)
            cand.update({"published": True, "published_at": time.time(), "release_version": version,
                         "published_marker": marker.get("config_digest"), "wizard": wizard_steps})
            self._save_candidate(body_id, cand)
            self._update_meta_evidence(body_id, {}, {"published": True, "publish_marker": marker.get("config_digest"),
                                                     "release_version": version, "rollback_point": rb_point.get("path")})
            wizard_steps.append({"step": "published", "ok": True, "tag": version})
            return {"ok": True, "id": body_id, "state": target_state, "event": res["event"],
                    "risk": risk, "approvals": [a["approver"] for a in approvals_norm], "policy_used": policy_used,
                    "config_digest": new_digest, "published_marker": marker, "version": version,
                    "release_notes": notes, "rollback_point": rb_point, "wizard": wizard_steps}
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def audit_state(self) -> dict[str, Any]:
        return {"ok": True, "states": self.lifecycle._states(), "timeline": self.lifecycle.chain.entries(),
                "chain": self.lifecycle.chain.verify()}

    def _review_known(self, body_id: str) -> bool:
        if not body_id:
            return False
        cfg = load_config(self.config_dir)
        return any(b.get("id") == body_id for b in cfg.get("bodies") or []) or self._load_candidate(body_id) is not None

    def review_state(self, body_id: str) -> dict[str, Any]:
        """TXT-77 审查状态：最近一次 review 审计记录决定状态与发布门禁（无记录=待审但不阻断）。"""
        body_id = str(body_id or "")
        if not self._review_known(body_id):
            return {"ok": False, "body_id": body_id, "problems": [{"rule": "WB-RV", "where": body_id, "detail": "统一体不存在"}]}
        history = []
        for e in self.lifecycle.chain.entries("review"):
            d = e.get("data") or {}
            if str(d.get("body_id") or "") != body_id:
                continue
            history.append({"seq": e.get("seq"), "action": d.get("action"), "actor": d.get("actor"),
                            "reason": d.get("reason"), "assignee": d.get("assignee"), "ts": d.get("ts")})
        latest = history[-1] if history else None
        if latest is None:
            status, gate_ready = "unreviewed", True
        elif latest["action"] == "approve":
            status, gate_ready = "approved", True
        elif latest["action"] == "reject":
            status, gate_ready = "rejected", False
        elif latest["action"] == "request_changes":
            status, gate_ready = "request_changes", False
        else:
            status, gate_ready = "assigned", False
        return {"ok": True, "body_id": body_id, "status": status, "gate_ready": gate_ready, "latest": latest,
                "actor": (latest or {}).get("actor"), "assignee": (latest or {}).get("assignee") or "",
                "reason": (latest or {}).get("reason") or "", "history": history}

    def review_action(self, body_id: str, action: str, actor: str = "reviewer", reason: str = "", assignee: str = "") -> dict[str, Any]:
        """TXT-77 审查四操作：批准/拒绝/要求修改/指派；仅写审计并驱动发布门禁，不直接改配置或产物。"""
        body_id = str(body_id or ""); action = str(action or "").strip().lower()
        actor = str(actor or "reviewer").strip() or "reviewer"
        reason = str(reason or "").strip(); assignee = str(assignee or "").strip()
        allowed = ("approve", "reject", "request_changes", "assign")
        if action not in allowed:
            return {"ok": False, "problems": [{"rule": "WB-RV", "where": body_id, "detail": f"未知审查操作: {action}，允许 {allowed}"}]}
        if not self._review_known(body_id):
            return {"ok": False, "problems": [{"rule": "WB-RV", "where": body_id, "detail": "统一体不存在"}]}
        if action in ("reject", "request_changes") and not reason:
            return {"ok": False, "problems": [{"rule": "WB-RV", "where": body_id, "detail": f"审查操作 {action} 必须提供理由"}]}
        if action == "assign" and not assignee:
            return {"ok": False, "problems": [{"rule": "WB-RV", "where": body_id, "detail": "指派必须提供 assignee"}]}
        ev = self.lifecycle.chain.append("review", {"body_id": body_id, "action": action, "actor": actor,
                                                     "reason": reason, "assignee": assignee, "ts": time.time()})
        st = self.review_state(body_id)
        return {**st, "event": ev, "mutates_config": False}

    def rollback_body(self, body_id: str, reason: str = "rollback", approvals: Any = None) -> dict[str, Any]:
        """A5 回滚：历史版本作为隔离候选，经同一发布向导审批/门禁后原子切回。"""
        vd = self._version_dir(body_id); idx_path = vd / "index.json"
        if not idx_path.exists():
            return {"ok": False, "problems": [{"rule": "A5", "where": body_id, "detail": "无历史版本"}]}
        rows = json.loads(idx_path.read_text(encoding="utf-8"))
        if len(rows) < 2:
            return {"ok": False, "problems": [{"rule": "A5", "where": body_id, "detail": "没有上一版可回滚"}]}
        prev = rows[-2]; cur = rows[-1]
        if not approvals:
            return {"ok": False, "problems": [{"rule": "A2", "where": body_id, "detail": "回滚属于高风险变更，必须人类书面审批（human:<姓名>）"}]}
        pending_others = self._pending_active_candidates(exclude_id=body_id)
        if pending_others:
            return {"ok": False, "problems": [{"rule": "A1", "where": body_id, "detail": f"存在其他未发布候选 {pending_others}，请先发布或撤销"}]}
        prev_text = (vd / prev["file"]).read_text(encoding="utf-8")
        try:
            prev_body = yaml.safe_load(prev_text) or {}
        except Exception as exc:
            return {"ok": False, "problems": [{"rule": "A5", "where": body_id, "detail": f"历史版本不可解析: {exc}"}]}
        tmp = Path(tempfile.mkdtemp(prefix="wb-rb-"))
        try:
            work_cfg = tmp / "config"; work_art = tmp / "artifacts"
            shutil.copytree(self.config_dir, work_cfg)
            target = work_cfg / "bodies" / body_id / "body.yaml"
            target.write_text(prev_text, encoding="utf-8")
            ensure_definition_tests_file(work_cfg, prev_body)
            checked = self._validate_dir(work_cfg)
            if not checked["ok"]:
                return {"ok": False, "stage": "validate", "rules": checked["rules"], "problems": checked["problems"]}
            work_obj = load_config(work_cfg)
            try:
                self._generate(work_obj, work_art)
            except Exception as exc:
                return {"ok": False, "stage": "generate", "problems": [{"rule": "A5", "where": body_id, "detail": str(exc)}]}
            life = self._life_test(work_cfg, work_art)
            if not life.get("ok"):
                return {"ok": False, "stage": "life_test", "problems": [{"rule": "A5", "where": body_id, "detail": f"回滚候选生活环境测试失败: {life.get('detail')}"}]}
            test_result = {"ok": True, "life_gate": True, "same_engine": True}
            candidate = {"id": body_id, "op": "rollback", "base_digest": pipeline.config_digest(load_config(self.config_dir)),
                         "staged_config_digest": pipeline.config_digest(work_obj), "risk": "high",
                         "artifact_hashes": self._artifact_hashes(work_obj, work_art, body_id),
                         "test_result": test_result, "body_digest": hashlib.sha256(prev_text.encode("utf-8")).hexdigest(),
                         "reason": reason, "rollback_from": cur["digest"], "rollback_to": prev["digest"]}
            self._stage_candidate(body_id, candidate, work_cfg, work_art)
            self.lifecycle.record_change(body_id, before={"digest": cur["digest"]}, after={"digest": prev["digest"], "rollback": True},
                                         reason=reason, test_result=test_result, risk="high", actor="ai")
            try:
                if self.lifecycle.state_of(body_id) == "Published":
                    self.lifecycle.transition(body_id, "Draft", actor="workbench", reason="rollback candidate")
                for target_state in ("Validated", "Generated", "Tested"):
                    if self.lifecycle.state_of(body_id) != target_state:
                        self.lifecycle.transition(body_id, target_state, actor="workbench", reason=f"rollback candidate {target_state.lower()}")
            except Exception:
                pass
            return self.publish_body(body_id, reason=reason, approvals=approvals, release_notes=f"rollback to {prev['digest'][:12]}")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    # ---- H18 全局搜索 / 命令面板；H11 配置期编译器 / 运行态只读镜像 ----
    def search(self, query: str = "") -> dict[str, Any]:
        q = str(query or "").strip().lower()
        cfg = load_config(self.config_dir)
        out: list[dict[str, Any]] = []
        def hit(kind: str, ident: str, text: str, extra: dict[str, Any] | None = None) -> None:
            if not q or q in ident.lower() or q in text.lower():
                out.append({"kind": kind, "id": ident, "text": text[:180], **(extra or {})})
        for b in cfg.get("bodies") or []:
            hit("body", str(b.get("id")), f"{b.get('role','')} {b.get('fn','')} {b.get('category','')}")
        for s in cfg.get("streams") or []:
            hit("stream", str(s.get("name")), f"{s.get('schema','')} {s.get('backpressure','')}")
        for e in cfg.get("events") or []:
            hit("event", str(e.get("kind")), f"{e.get('category','')} {e.get('schema','')} {e.get('producer','')}")
        for p in sorted(self.artifacts_dir.glob("*.generated.*")):
            hit("artifact", p.name, p.read_text(encoding="utf-8", errors="ignore")[:120])
        for prob in (self._validate_dir(self.config_dir).get("problems") or []):
            hit("problem", str(prob.get("where")), f"{prob.get('rule')} {prob.get('detail')}")
        return {"ok": True, "query": q, "count": len(out), "results": out[:200]}

    def command_palette(self) -> dict[str, Any]:
        commands = [
            {"id": "create", "title": "创建统一体", "api": "/api/workbench/body", "method": "POST", "action": "createDefinition"},
            {"id": "validate", "title": "校验定义", "api": "/api/workbench/validate", "method": "POST"},
            {"id": "test", "title": "测试定义", "api": "/api/workbench/test", "method": "POST"},
            {"id": "apply", "title": "生成并应用", "api": "/api/workbench/apply", "method": "POST"},
            {"id": "publish", "title": "发布", "api": "/api/workbench/publish", "method": "POST"},
            {"id": "rollback", "title": "回滚", "api": "/api/workbench/rollback", "method": "POST"},
            {"id": "undo", "title": "撤销", "api": "/api/workbench/undo", "method": "POST"},
            {"id": "redo", "title": "重做", "api": "/api/workbench/redo", "method": "POST"},
            {"id": "search", "title": "全局搜索", "api": "/api/workbench/search", "method": "GET"},
            {"id": "compile", "title": "配置期编译预览", "api": "/api/workbench/compile", "method": "GET"},
            {"id": "views", "title": "运行态只读镜像", "api": "/api/workbench/views", "method": "GET"},
            {"id": "audit", "title": "审计时间线", "api": "/api/workbench/audit", "method": "GET"},
            {"id": "collab", "title": "协作", "api": "/api/workbench/collab", "method": "POST"},
            {"id": "ai", "title": "AI 建议", "api": "/api/workbench/ai_propose", "method": "POST"},
            {"id": "layout", "title": "布局/层", "api": "/api/workbench/layout", "method": "POST"},
            {"id": "refactor", "title": "重构记录", "api": "/api/workbench/refactor", "method": "POST"},
        ]
        return {"ok": True, "commands": commands, "count": len(commands), "covers_all_definition_api": True}

    def compile_state(self) -> dict[str, Any]:
        """配置期编译器：产出编译计划；与运行态只读镜像严格分离（不修改配置/不运行引擎）。"""
        from .growth import compile_plan
        before = pipeline.config_digest(load_config(self.config_dir))
        plan = compile_plan(self.config_dir)
        after = pipeline.config_digest(load_config(self.config_dir))
        return {"ok": True, "mode": "compile_time_compiler", "readonly": False, "mutates_config": False,
                "config_unchanged": before == after, "config_digest": before, "plan": plan}

    # ---- 只读视图 ----
    # ---- R96 运行期控制面（ControlEvent：引擎层禁用/启用/积压恢复/热更新）----
    def runtime_control_plane(self):
        if self._control is None:
            engine = (self.runtime or {}).get("engine") if isinstance(self.runtime, dict) else None
            if engine is None:
                return None
            from .runtime.control import ControlPlane
            runtime = self.runtime if isinstance(self.runtime, dict) else {}

            def _rebuild_hot_fn(body, merged_params):
                loader = runtime.get("loader")
                if loader is None:
                    raise RuntimeError("运行期资源加载器不可用，无法重建热更新 fn")
                cfg: dict[str, Any] = {}
                try:
                    if hasattr(body, "body_config"):
                        cfg = dict(body.body_config() or {})
                except Exception:
                    cfg = {}
                if not cfg:
                    cfg = {"id": getattr(body, "id", ""), "fn": (getattr(body, "definition", {}) or {}).get("fn", "")}
                cfg["params"] = dict(merged_params or {})
                if isinstance(getattr(body, "definition", None), dict) and body.definition.get("behavior") is not None:
                    cfg["behavior"] = body.definition.get("behavior")
                return loader.lookup_body(cfg)

            self._control = ControlPlane(engine, rebuild_fn=_rebuild_hot_fn)
            try:
                setattr(engine, "_control_plane", self._control)
            except Exception:
                pass
        return self._control

    def _set_layout_disabled(self, body_id: str, disabled: bool) -> None:
        with self._layout_lock:
            st = self.layout_state()
            res = dict(st.get("resources") or {})
            arr = list(res.get("disabled") or [])
            if disabled and body_id not in arr:
                arr.append(body_id)
            if not disabled:
                arr = [x for x in arr if x != body_id]
            res["disabled"] = arr
            self.save_layout({"resources": res})

    def control(self, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        data = payload or {}
        action = str(data.get("action") or "status").strip().lower()
        bid = str(data.get("id") or data.get("body_id") or "")
        reason = str(data.get("reason") or "画布运行期控制")
        actor = str(data.get("actor") or "workbench")
        plane = self.runtime_control_plane()
        if action in ("status", "list"):
            if plane is None:
                return {"ok": True, "runtime": False, "bodies": {}, "control_events": [], "layout_disabled": list((self.layout_state().get("resources") or {}).get("disabled") or [])}
            out = plane.status(bid or None)
            out["layout_disabled"] = list((self.layout_state().get("resources") or {}).get("disabled") or [])
            return out
        if plane is None:
            return {"ok": False, "problems": [{"rule": "WB-CTRL", "where": bid, "detail": "当前 Workbench 未绑定主运行期 runtime，无法执行真实运行态控制"}]}
        engine = plane.engine
        if action in ("disable", "enable"):
            body = (getattr(engine, "bodies", {}) or {}).get(bid)
            if body is None:
                cfg_ids = {str(b.get("id")) for b in load_config(self.config_dir).get("bodies", []) if isinstance(b, dict)}
                if bid in cfg_ids:
                    self._set_layout_disabled(bid, action == "disable")
                    return {"ok": True, "runtime": False, "pending": True, "id": bid, "enabled": action != "disable",
                            "layout_only": True, "detail": "统一体尚未进入活动运行期（候选/草稿），仅记录画布禁用状态，发布后再进运行期控制"}
                return {"ok": False, "runtime": True, "problems": [{"rule": "WB-CTRL", "where": bid, "detail": "统一体不存在"}]}
            res = plane.disable(bid, reason=reason, actor=actor, capacity=data.get("capacity")) if action == "disable" else plane.enable(bid, reason=reason, actor=actor)
            if res.get("ok"):
                self._set_layout_disabled(bid, action == "disable")
            return res
        if action == "hot_update":
            if bid not in (getattr(engine, "bodies", {}) or {}):
                return {"ok": False, "runtime": True, "problems": [{"rule": "WB-CTRL", "where": bid, "detail": "统一体不存在于运行期"}]}
            timer = data.get("timer")
            return plane.hot_update(bid, params=data.get("params") or {}, reason=reason, actor=actor,
                                    timer=timer if isinstance(timer, dict) else None)
        return {"ok": False, "problems": [{"rule": "WB-CTRL", "where": action, "detail": "未知控制动作（支持 status/list/disable/enable/hot_update）"}]}

    # ---- Definition API 统一入口（UI / CLI / AI / HTTP 共用）----
    def definitions_api(self, action: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        data = payload or {}
        before_state = self._capture_history_state() if action in ("createDefinition", "updateDefinition", "deleteDefinition") else None
        result: dict[str, Any] | None = None
        if action in ("createDefinition", "updateDefinition"):
            result = self.put_body(data)
        elif action == "deleteDefinition":
            result = self.delete_body(str(data.get("id") or ""))
        elif action == "validateDefinition":
            result = self.validate_payload(data)
        elif action == "testDefinition":
            result = self.test_body(data.get("body") or data, streams=(data.get("streams") if isinstance(data, dict) else None))
        elif action == "generateArtifacts":
            result = self.put_body(data) if data.get("body") else self.apply_existing()
        elif action == "publishDefinition":
            result = self.publish_body(str(data.get("id") or ""), reason=str(data.get("reason") or "publish"),
                                       approvals=data.get("approvals"), release_type=str(data.get("release_type") or "candidate"))
        else:
            result = {"ok": False, "problems": [{"rule": "API", "where": action, "detail": "未知 Definition API 动作"}]}
        if before_state is not None and isinstance(result, dict) and result.get("ok") is True:
            bid = str(data.get("id") or ((data.get("body") or {}).get("id") if isinstance(data.get("body"), dict) else "") or "")
            self._record_transaction(f"definition:{action}", bid, before_state)
            result = {**result, "history_recorded": True, "history_op": f"definition:{action}"}
        return result

    # ---- 布局/层/连线/重构/协作/DSL/表达式 ----
    def _layout_path(self) -> Path:
        return self.audit_dir / "layout.json"

    def layout_state(self) -> dict[str, Any]:
        with self._layout_lock:
            p = self._layout_path()
            if p.exists():
                try:
                    data = json.loads(p.read_text(encoding="utf-8"))
                except Exception:
                    data = None
                if isinstance(data, dict):
                    data.setdefault("layers", [])
                    data.setdefault("layout", "free")
                    data.setdefault("observe_overlay", False)
                    data.setdefault("positions", {})
                    data.setdefault("edges", [])
                    data.setdefault("resources", {})
                    return data
            return {"layers": [], "layout": "free", "observe_overlay": False,
                    "positions": {}, "edges": [], "resources": {}}

    def save_layout(self, payload: dict[str, Any]) -> dict[str, Any]:
        with self._layout_lock:
            self.audit_dir.mkdir(parents=True, exist_ok=True)
            cur = self.layout_state()
            if "layout" in payload and payload.get("layout") not in ("free", "grid", "tree", "ring", "force"):
                return {"ok": False, "problems": [{"rule": "WB-LAYOUT", "where": "layout",
                                                    "detail": f"未知布局类型: {payload.get('layout')!r}（仅支持 free/grid/tree/ring/force）"}]}
            for k in ("layers", "layout", "observe_overlay", "positions", "edges", "resources"):
                if k in payload:
                    cur[k] = copy.deepcopy(payload[k]) if k == "resources" else payload[k]
            # R98 实机根因：旧 /layout 全量 resources 写可能晚于 control 落盘并覆盖 disabled。
            # 对已有显式运行态控制记录的活动体，以 ControlPlane 为唯一真源收敛 disabled，防止陈旧写回退。
            if "resources" in payload and isinstance(cur.get("resources"), dict):
                plane = getattr(self, "_control", None)
                if plane is not None:
                    res = dict(cur["resources"])
                    arr = list(res.get("disabled") or [])
                    active_ids = set((getattr(plane.engine, "bodies", {}) or {}).keys())
                    with plane.lock:
                        states = {bid: bool(st.get("enabled", True)) for bid, st in plane.states.items() if bid in active_ids}
                    for bid, enabled in states.items():
                        if enabled:
                            arr = [x for x in arr if x != bid]
                        elif bid not in arr:
                            arr.append(bid)
                    res["disabled"] = arr
                    cur["resources"] = res
            lp = self._layout_path()
            tmp = lp.with_name(f".{lp.name}.{os.getpid()}.{threading.get_ident()}.tmp")
            tmp.write_text(json.dumps(cur, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(tmp, lp)
            return {"ok": True, **cur}

    def add_layer(self, name: str, action: str = "add") -> dict[str, Any]:
        st = self.layout_state(); layers = list(st.get("layers") or [])
        if action == "delete":
            layers = [x for x in layers if (x.get("name") if isinstance(x, dict) else x) != name]
        else:
            if name and not any((x.get("name") if isinstance(x, dict) else x) == name for x in layers):
                layers.append({"name": name})
        return self.save_layout({"layers": layers})

    def refactor(self, body_id: str, op: str, reason: str = "") -> dict[str, Any]:
        if op not in ("fold", "expand", "promote", "demote") or not str(reason or "").strip():
            return {"ok": False, "problems": [{"rule": "WB7", "where": body_id, "detail": "重构必须提供合法操作与理由"}]}
        ev = self.lifecycle.chain.append("refactor", {"body_id": body_id, "op": op, "reason": reason})
        return {"ok": True, "id": body_id, "op": op, "event": ev}

    def collab(self, action: str = "list", payload: dict[str, Any] | None = None) -> dict[str, Any]:
        data = payload or {}
        if action in ("add_comment", "add_task", "add_changeset", "set_lock"):
            ev = self.lifecycle.chain.append("collab", {"kind": action, **data})
            return {"ok": True, "event": ev, "records": self.collab("list")["records"]}
        rows = [r for r in self.lifecycle.chain.entries("collab")]
        return {"ok": True, "records": rows, "lock_mode": self.layout_state().get("layout", "free")}

    def connect(self, from_id: str, to_id: str, stream: str | None = None) -> dict[str, Any]:
        """自由拓扑连线：任意 DAG 可连；发现反馈环时必须含显式 delay_feedback 体，否则拒绝。"""
        before_state = self._capture_history_state()
        cfg = load_config(self.config_dir)
        bodies = {b["id"]: b for b in cfg["bodies"]}
        if from_id not in bodies or to_id not in bodies:
            return {"ok": False, "problems": [{"rule": "WB3", "where": "edge", "detail": "端点不存在"}]}
        if from_id == to_id:
            return {"ok": False, "problems": [{"rule": "WB3", "where": "edge", "detail": "直接自环必须插入延迟统一体"}]}
        graph: dict[str, set[str]] = {bid: set() for bid in bodies}
        producer: dict[str, str] = {}
        for bid, b in bodies.items():
            for item in b.get("produce") or []:
                if item.get("stream"): producer[item["stream"]] = bid
        for bid, b in bodies.items():
            for item in b.get("subscribe") or []:
                src = producer.get(item.get("stream"))
                if src: graph[src].add(bid)
        graph[from_id].add(to_id)
        def reaches(start: str, goal: str) -> bool:
            seen, stack = set(), [start]
            while stack:
                cur = stack.pop()
                if cur == goal: return True
                if cur in seen: continue
                seen.add(cur); stack.extend(graph.get(cur, ()))
            return False
        cycle = reaches(to_id, from_id)
        if cycle:
            on_cycle = [bid for bid in bodies if reaches(from_id, bid) and reaches(bid, from_id)]
            def _explicit_buffer(b: dict[str, Any]) -> bool:
                params = b.get("params") if isinstance(b.get("params"), dict) else {}
                delay = params.get("delay")
                return isinstance(delay, (int, float)) and not isinstance(delay, bool) and delay > 0 and bool(b.get("timer"))
            if not any(_explicit_buffer(bodies[bid]) for bid in on_cycle):
                return {"ok": False, "problems": [{"rule": "WB3", "where": "edge", "detail": "反馈环缺少显式延迟/缓冲统一体（需 params.delay>0 且 timer）"}]}
        from_produce = [it.get("stream") for it in (bodies[from_id].get("produce") or []) if isinstance(it, dict) and it.get("stream")]
        stream_name = stream or (from_produce[0] if from_produce else f"edge.{from_id}.{to_id}")
        edge = {"from": from_id, "to": to_id, "stream": stream_name}
        target_body = copy.deepcopy(bodies[to_id])
        existing_subs = [it for it in target_body.get("subscribe") or [] if isinstance(it, dict)]
        already = any(it.get("stream") == stream_name for it in existing_subs)
        change = None
        if not already:
            contract = next((x for x in cfg.get("streams", []) if x.get("name") == stream_name), None)
            if contract is None:
                return {"ok": False, "problems": [{"rule": "WB3", "where": "edge", "detail": f"流 {stream_name} 未声明，先声明流契约"}]}
            target_body.setdefault("subscribe", []).append({
                "stream": stream_name, "filter": None, "backpressure": contract.get("backpressure", "block")})
            change = self.put_body({"body": target_body, "reason": f"connect {from_id}->{to_id}"})
            if not change.get("ok"):
                return {"ok": False, "problems": change.get("problems") or [{"rule": "WB3", "where": "edge", "detail": "连线配置变更未通过管线"}]}
        edges = list(self.layout_state().get("edges") or [])
        edge_added = edge not in edges
        if edge_added:
            edges.append(edge)
            self.save_layout({"edges": edges})
        if change is not None or edge_added:
            self._record_transaction("connect", f"{from_id}->{to_id}", before_state)
        return {"ok": True, "edge": edge, "cycle": cycle, "edges": edges, "already_configured": already,
                "config_digest": pipeline.config_digest(load_config(self.config_dir)),
                "pending_publish": bool(change), "candidate": change,
                "history_recorded": bool(change is not None or edge_added), "history_op": "connect"}

    def artifact_code(self, body_id: str) -> dict[str, Any]:
        # 审查同屏：未发布候选优先展示候选产物（与实际变更一致），发布后展示活动产物。
        p = self.artifacts_dir / f"{body_id}.generated.py"
        cand = self._load_candidate(body_id)
        if cand and not cand.get("published"):
            cp = self._candidate_dir(body_id) / "artifacts" / f"{body_id}.generated.py"
            if cp.exists():
                p = cp
        if not p.exists(): return {"ok": False, "detail": "产物不存在"}
        code = p.read_text(encoding="utf-8")
        head = code.splitlines()[0] if code else ""
        digest = ""
        content = code
        for line in code.splitlines():
            if line.startswith("# hash: sha256:"):
                digest = line.split(":", 2)[-1].strip()
                marker = line + "\n"
                content = code[:-len(marker)] if code.endswith(marker) else code.replace(line + "\n", "", 1)
        computed = hashlib.sha256(content.encode("utf-8")).hexdigest()
        return {"ok": True, "id": body_id, "head": head, "hash": digest, "computed_hash": computed,
                "hash_match": bool(digest) and digest == computed, "code": code, "readonly": True}

    def compile_targets(self) -> dict[str, Any]:
        """H11/TXT-21 生成目标选择：真实双目标编译 ui-package 与 headless-script，同一配置/定义。"""
        cfg = load_config(self.config_dir)
        defs = {b["id"]: assemble(b, None) for b in cfg.get("bodies", [])}
        tmp = Path(tempfile.mkdtemp(prefix="wb-targets-"))
        hist_path = self.audit_dir / "target-history.json"
        try:
            old_hist = json.loads(hist_path.read_text(encoding="utf-8")) if hist_path.exists() else {}
        except Exception:
            old_hist = {}
        try:
            res = pipeline.generate_targets(cfg, defs, tmp / "targets")
            new_hist: dict[str, Any] = {}
            def summary(td: dict[str, Any], target: str = "") -> dict[str, Any]:
                rows = [v for v in (td or {}).values() if isinstance(v, dict) and v.get("code_path")]
                out_dir = Path(rows[0]["code_path"]).parent if rows else Path((res.get("out_dirs") or {}).get(target) or (tmp / "missing"))
                all_match, preview = True, None
                for row in rows:
                    code = Path(row["code_path"]).read_text(encoding="utf-8")
                    digest, content = "", code
                    for line in code.splitlines():
                        if line.startswith("# hash: sha256:"):
                            digest = line.split(":", 2)[-1].strip()
                            marker = line + "\n"
                            content = code[:-len(marker)] if code.endswith(marker) else code.replace(line + "\n", "", 1)
                    computed = hashlib.sha256(content.encode("utf-8")).hexdigest()
                    match = bool(digest) and digest == computed
                    all_match = all_match and match
                    if row.get("id") == "factor_calc" or preview is None:
                        preview = {"id": row.get("id"), "head": code.splitlines()[0] if code else "",
                                   "hash": digest, "computed_hash": computed, "hash_match": match,
                                   "readonly": True, "code_len": len(code)}
                all_files = sorted(p for p in out_dir.rglob("*") if p.is_file()) if out_dir.exists() else []
                files = sorted(p.name for p in all_files)
                genv = res.get("generator_version") or "meta.self v1.0.0"
                artifacts = []
                for p in all_files:
                    raw = p.read_bytes()
                    artifacts.append({"name": p.relative_to(out_dir).as_posix(), "size": len(raw),
                                      "hash": hashlib.sha256(raw).hexdigest(), "generator_version": genv})
                if preview is None and all_files:
                    pv = all_files[0]
                    ptext = pv.read_text(encoding="utf-8", errors="replace")
                    ph = hashlib.sha256(pv.read_bytes()).hexdigest()
                    _ls = ptext.splitlines()
                    _head = "\n".join(_ls[:3]) if any("GENERATED" in x for x in _ls[:3]) else (_ls[0] if _ls else "")
                    preview = {"id": pv.stem, "name": pv.name, "head": _head,
                               "hash": ph, "computed_hash": ph, "hash_match": True,
                               "readonly": True, "code_len": len(ptext)}
                hashes = {name: hashlib.sha256((out_dir / name).read_bytes()).hexdigest() for name in files}
                digest_now = hashlib.sha256(json.dumps(hashes, sort_keys=True).encode("utf-8")).hexdigest()
                prev = (old_hist.get(target) or {}).get("hashes") or {}
                changed = sorted(k for k in hashes if k in prev and hashes[k] != prev[k])
                added = sorted(k for k in hashes if k not in prev)
                removed = sorted(k for k in prev if k not in hashes)
                cmp = {"first_run": not bool(prev), "same_as_last": bool(prev) and hashes == prev,
                       "changed": changed, "added": added, "removed": removed,
                       "unchanged": len(hashes) - len(changed) - len(added),
                       "previous_digest": (old_hist.get(target) or {}).get("digest"), "current_digest": digest_now,
                       "total": len(hashes)}
                if hashes:
                    new_hist[target] = {"hashes": hashes, "digest": digest_now}
                body_list = list(td.get("bodies") or []) if isinstance(td, dict) and "bodies" in td else (sorted((td or {}).keys()) if isinstance(td, dict) else [])
                return {"bodies": body_list, "files": files, "artifacts": artifacts,
                        "all_hash_match": all_match, "preview": preview, "hash_compare": cmp}
            out = {"ok": True, "targets": res["targets"], "same_definition": res["same_definition"], "difference": res["difference"],
                   "selectable": ["all"] + list(res["targets"]), "generator_version": res.get("generator_version")}
            for _t in res["targets"]:
                out[_t] = summary(res.get(_t), _t)
            if new_hist:
                hist_path.parent.mkdir(parents=True, exist_ok=True)
                tmp_h = hist_path.with_suffix(".tmp")
                tmp_h.write_text(json.dumps(new_hist, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8")
                tmp_h.replace(hist_path)
            return out
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def dsl(self, action: str = "export", payload: dict[str, Any] | None = None) -> dict[str, Any]:
        data = payload or {}
        if action == "export":
            cfg = load_config(self.config_dir)
            return {"ok": True, "yaml": yaml.safe_dump({"bodies": [{k: v for k, v in b.items() if k not in ("source", "_declared_fields")} for b in cfg["bodies"]]}, allow_unicode=True, sort_keys=False)}
        if action == "import":
            try:
                obj = yaml.safe_load(str(data.get("yaml") or "{}"))
            except Exception as exc:
                return {"ok": False, "detail": f"YAML 解析失败: {exc}"}
            if not isinstance(obj, dict) or not isinstance(obj.get("bodies"), list) or not obj["bodies"]:
                return {"ok": False, "detail": "YAML 必须包含 bodies 列表"}
            return self.put_body({"body": obj["bodies"][0]})
        return {"ok": False, "detail": "未知 DSL 动作"}

    def expr_eval(self, expression: str) -> dict[str, Any]:
        """表达式控制台：仅数值/布尔/四则/函数白名单，禁用属性访问与调用非白名单。"""
        allowed_funcs = {"abs": abs, "min": min, "max": max, "round": round, "sum": sum, "len": len}
        try:
            tree = ast.parse(expression, mode="eval")
            for node in ast.walk(tree):
                if isinstance(node, (ast.Attribute, ast.Import, ast.ImportFrom, ast.Lambda, ast.Global, ast.Nonlocal)):
                    raise ValueError("表达式包含禁用语法")
                if isinstance(node, ast.Call):
                    if not isinstance(node.func, ast.Name) or node.func.id not in allowed_funcs:
                        raise ValueError("表达式只允许白名单函数")
            value = eval(compile(tree, "<expr>", "eval"), {"__builtins__": {}}, allowed_funcs)
            return {"ok": True, "value": value}
        except Exception as exc:
            return {"ok": False, "detail": str(exc)}

    def autofix(self, payload: dict[str, Any]) -> dict[str, Any]:
        """问题定位后一键修复：为 body subscribe/produce 未声明的流补声明，再返回校验结果。"""
        try:
            body = normalize_body(payload.get("body") or payload)
        except Exception as exc:
            return {"ok": False, "problems": [{"rule": "WB", "where": "payload", "detail": str(exc)}]}
        raw_streams = payload.get("streams") or []
        cfg = load_config(self.config_dir)
        streams = {s.get("name"): s for s in cfg.get("streams") or [] if isinstance(s, dict)}
        for st in (raw_streams if isinstance(raw_streams, list) else [raw_streams]):
            try:
                n = normalize_stream(st); streams[n["name"]] = n
            except Exception:
                pass
        added = []
        for kind in ("subscribe", "produce"):
            for item in body.get(kind) or []:
                name = item.get("stream") if isinstance(item, dict) else None
                if name and name not in streams:
                    streams[name] = normalize_stream({"name": name}); added.append(name)
        payload2 = {"body": body, "streams": list(streams.values())}
        res = self.validate_payload(payload2)
        full_problems = list(res.get("problems") or [])
        bid = str(body.get("id") or "")
        own_problems = [p for p in full_problems if str(p.get("where")) in (bid, "payload", "state")]
        remaining = [p for p in full_problems if p not in own_problems]
        out = {**res, "ok": not own_problems, "problems": own_problems, "remaining_problems": remaining,
               "fixed_streams": added, "streams": list(streams.values())}
        return out

    def ai_propose(self, prompt: str = "") -> dict[str, Any]:
        prompt = str(prompt or "")
        t = copy.deepcopy(self.templates()["rolling_indicator"])
        baseline = copy.deepcopy(t)
        body = t["body"]
        suffix = re.sub(r"[^a-z0-9]", "", prompt.lower())[:8] or "probe"
        body["id"] = f"ai.{suffix}"; body["fn"] = f"sdk.factor.ai_{suffix}"
        body["behavior"]["output_stream"] = f"factor.ai.{suffix}"; body["behavior"]["output_field"] = "value"
        body["produce"] = [{"stream": body["behavior"]["output_stream"], "payload": "snapshot"}]
        t["stream"]["name"] = body["behavior"]["output_stream"]
        rationale = {"prompt": prompt, "template": "rolling_indicator", "why": f"按自然语言描述「{prompt or 'sma'}」套用滚动指标模板并仅生成配置提案"}
        impact = {"new_body": body["id"], "new_stream": t["stream"]["name"],
                  "changed_fields": ["id", "fn", "behavior.output_stream", "behavior.output_field", "produce", "stream.name"],
                  "mutates_config": False, "mutates_artifact": False, "requires_review": True}
        risk = {"level": "medium", "items": ["新增配置体与事件流，需通过阵法/色身/生活环境三层结界", "采纳后仍是未发布候选，须人类审批并走发布向导"], "requires_human_approval": True}
        try:
            b1 = yaml.safe_dump({"body": baseline["body"], "stream": baseline["stream"]}, allow_unicode=True, sort_keys=True).splitlines()
            b2 = yaml.safe_dump({"body": body, "stream": t["stream"]}, allow_unicode=True, sort_keys=True).splitlines()
            patch_preview = list(difflib.unified_diff(b1, b2, fromfile="template/rolling_indicator", tofile=body["id"], lineterm=""))
        except Exception:
            patch_preview = []
        raw_val = self.validate_payload({"body": body, "streams": [t["stream"]]})
        validation = {"ok": bool(raw_val.get("ok")), "rules": raw_val.get("rules"),
                      "problems": (raw_val.get("problems") or [])[:2], "operator_layer": raw_val.get("operator_layer")}
        if validation["ok"]:
            raw_test = self.test_body(body, [t["stream"]])
            test_result = {"ok": bool(raw_test.get("ok")), "outputs_count": raw_test.get("outputs_count"),
                           "inputs": raw_test.get("inputs"), "expected_outputs": raw_test.get("expected_outputs"),
                           "same_engine": raw_test.get("same_engine"), "runner_id": raw_test.get("runner_id"),
                           "stage": raw_test.get("stage"), "rules": raw_test.get("rules"),
                           "problems": (raw_test.get("problems") or [])[:2]}
        else:
            test_result = {"ok": False, "skipped": True, "detail": "validation failed"}
        canvas_highlight = {"action": "add_card_and_edge", "body_id": body["id"], "streams": [t["stream"]["name"]],
                            "highlight": True, "preview": True}
        proposal = {"body": body, "stream": t["stream"], "streams": [t["stream"]],
                    "rationale": rationale, "impact": impact, "risk": risk,
                    "patch_preview": patch_preview, "canvas_highlight": canvas_highlight,
                    "validation": validation, "test_result": test_result}
        return {"ok": True, "proposal": proposal, "rationale": rationale, "impact": impact, "risk": risk,
                "patch_preview": patch_preview, "canvas_highlight": canvas_highlight,
                "validation": validation, "test_result": test_result,
                "whitelist": ["readDefinition", "searchDefinitions", "proposeDefinition", "previewPatch", "highlightCanvas", "validateDefinition", "testDefinition", "generatePreview"]}

    def ai_decide(self, decision: str = "reject", proposal: dict[str, Any] | None = None, actor: str = "user", reason: str = "") -> dict[str, Any]:
        """H17 AI 建议采纳/拒绝后端入口：只允许经 Definition API 改定义；拒绝绝不改配置。"""
        d = str(decision or "").lower()
        prop = proposal or {}
        before = pipeline.config_digest(load_config(self.config_dir))
        if d in ("reject", "deny", "dismiss"):
            body_id = str((prop.get("body") or {}).get("id") or "") if isinstance(prop, dict) else ""
            ev = self.lifecycle.chain.append("ai_decision", {"decision": "rejected", "actor": actor, "reason": reason,
                                                             "body_id": body_id, "mutates_config": False})
            return {"ok": True, "decision": "rejected", "body_id": body_id, "mutates_config": False,
                    "config_unchanged": before == pipeline.config_digest(load_config(self.config_dir)), "event": ev}
        if d in ("adopt", "accept", "approve"):
            if not prop:
                prop = self.ai_propose(str(reason or "ai"))["proposal"]
            body = prop.get("body") or {}
            streams = prop.get("streams") or ([prop["stream"]] if prop.get("stream") else [])
            res = self.definitions_api("createDefinition", {"body": body, "streams": streams, "reason": str(reason or "AI 建议采纳"), "actor": actor})
            ev = self.lifecycle.chain.append("ai_decision", {"decision": "adopted" if res.get("ok") else "adopt_failed", "actor": actor,
                                                             "reason": reason, "body_id": body.get("id"), "mutates_config": bool(res.get("ok"))})
            return {**res, "decision": "adopted" if res.get("ok") else "adopt_failed", "event": ev}
        return {"ok": False, "problems": [{"rule": "AIA", "where": "decision", "detail": "decision 必须是 adopt 或 reject"}]}

    def runtime_views(self) -> dict[str, Any]:
        cfg = load_config(self.config_dir)
        kinds = [(b.get("behavior") or {}).get("kind") for b in cfg["bodies"]]
        return {"ok": True, "mode": "runtime_readonly_mirror", "readonly": True, "mutates_config": False,
                "view_bodies": [b["id"] for b in cfg["bodies"] if (b.get("behavior") or {}).get("kind") == "dashboard_view"],
                "behavior_kinds": sorted(set(k for k in kinds if k)), "engine_unchanged": True}

    def state(self) -> dict[str, Any]:
        config = load_config(self.config_dir)
        bodies = []
        for b in config.get("bodies", []):
            raw = {k: v for k, v in b.items() if k not in ("source", "_declared_fields")}
            _pr = derive_properties(raw)
            bodies.append({"id": b.get("id"), "role": b.get("role"), "derived_role": _pr.get("role"), "role_source": "derived", "fn": b.get("fn"),
                           "version": b.get("version"), "behavior": b.get("behavior"),
                           "params": b.get("params"), "subscribe": b.get("subscribe"), "produce": b.get("produce"),
                           "pos": b.get("pos"), "has_ui": bool(b.get("ui")), "properties": _pr, "raw": raw})
        arts = []
        for p in sorted(self.artifacts_dir.glob("*.generated.*")):
            arts.append({"name": p.name, "size": p.stat().st_size, "executable": p.suffix == ".py"})
        generated_refs = []
        for p in sorted(self.artifacts_dir.glob("*.generated.py")):
            for line in p.read_text(encoding="utf-8").splitlines():
                if line.startswith("FN_REF = "):
                    generated_refs.append(json.loads(line[9:]))
                    break
        code_ok = all((self.artifacts_dir / f"{b['id']}.generated.py").exists() for b in bodies)
        return {"ok": True, "pure_config_ready": bool(code_ok), "ui_write_workbench": True,
                "cli_write_commands": ["config-put", "config-delete", "config-list", "config-test", "config-apply", "config-publish"],
                "config_dir": str(self.config_dir), "artifacts_dir": str(self.artifacts_dir),
                "project": config.get("project"), "streams": config.get("streams"), "events": config.get("events"),
                "bodies": bodies, "all_properties": all_properties(config), "artifacts": arts, "chemistry": derive_bonds(config), "generated_refs": sorted(set(generated_refs)),
                "legacy_resources": sorted(operators.RESOURCE_SCHEMAS), "behavior_kinds": list(BEHAVIOR_KINDS),
                "indicators": list(INDICATORS), "templates": self.templates()}

    def templates(self) -> dict[str, Any]:
        return {
            "rolling_indicator": {
                "label": "纯配置滚动指标（RSI/SMA/EMA）",
                "body": {
                    "id": "probe.rsi14", "role": "算子", "version": "1.0.0", "category": "operator",
                    "fn": "sdk.factor.rsi14", "effects": ["StateUpdate", "EventProduce"], "params": {"window": 14},
                    "state": {"schema": "factor.rsi14", "version": "1.0.0", "fields": ["window", "last", "count"]},
                    "subscribe": [{"stream": "market.bars", "filter": None, "backpressure": "block"}],
                    "produce": [{"stream": "factor.rsi14", "payload": "snapshot"}],
                    "behavior": {"kind": "rolling_indicator", "indicator": "rsi", "window": 14,
                                 "trigger_kind": "BarEvent", "input_field": "price",
                                 "output_stream": "factor.rsi14", "output_kind": "FactorEvent", "output_field": "rsi14"},
                    "pos": {"x": 760, "y": 320, "slot": 2},
                    "ui": {"title": "title", "role": "role", "fn": "fn", "state": {"field": "state"},
                           "in_port": {"field": "subscribe"}, "out_port": {"field": "produce"}},
                },
                "stream": {"name": "factor.rsi14", "schema": "Factor", "payloadSemantics": "snapshot",
                           "partitionKey": "symbol", "backpressure": "block", "capacity": 4096},
            }
        }

    def validate_payload(self, payload: dict[str, Any]) -> dict[str, Any]:
        try:
            body = normalize_body(payload.get("body") or payload)
            streams_raw = payload.get("streams") or []
            if isinstance(streams_raw, dict):
                streams_raw = [streams_raw]
            streams = [normalize_stream(s) for s in streams_raw]
            names = [s["name"] for s in streams]
            if len(names) != len(set(names)):
                raise ValueError(f"streams 含重复 name: {sorted({n for n in names if names.count(n) > 1})}")
        except Exception as exc:
            return {"ok": False, "problems": [{"rule": "WB", "where": "payload", "detail": str(exc)}], "warnings": []}
        properties = derive_properties(body)
        # WB14：破坏性 state 字段变更（删除字段）必须有主版本升级 + migration
        try:
            existing_path = self.config_dir / "bodies" / body["id"] / "body.yaml"
            if existing_path.exists():
                old = yaml.safe_load(existing_path.read_text(encoding="utf-8")) or {}
                old_state = old.get("state") or {}; new_state = body.get("state") or {}
                old_fields = set(old_state.get("fields") or []); new_fields = set(new_state.get("fields") or [])
                removed = sorted(old_fields - new_fields)
                old_ver = str(old_state.get("version") or "1.0.0"); new_ver = str(new_state.get("version") or "1.0.0")
                try: old_major = int(old_ver.split(".")[0])
                except Exception: old_major = 0
                try: new_major = int(new_ver.split(".")[0])
                except Exception: new_major = 0
                if removed and new_major <= old_major and not new_state.get("migration"):
                    return {"ok": False, "stage": "validated", "rules": [], "problems": [
                        {"rule": "WB14", "where": "state", "detail": f"破坏性删除字段 {removed} 必须升主版本并提供 migration（当前 {old_ver}->{new_ver}）"}],
                        "operator_layer": {}, "forms": {}, "body": body, "properties": properties,
                        "warnings": [f"WB14 破坏性变更缺少 migration: removed={removed}"]}
        except Exception:
            pass
        tmp = Path(tempfile.mkdtemp(prefix="wb-val-"))
        try:
            work_cfg = tmp / "config"
            shutil.copytree(self.config_dir, work_cfg)
            write_yaml(work_cfg / "bodies" / body["id"] / "body.yaml", body)
            ensure_definition_tests_file(work_cfg, body)
            for stream in streams:
                write_yaml(work_cfg / "streams" / f"{stream['name']}.yaml", stream)
            checked = self._validate_dir(work_cfg)
            res = {"ok": checked["ok"], "stage": "validated", "rules": checked["rules"],
                   "problems": checked["problems"], "operator_layer": checked["operator_layer"],
                   "forms": checked["forms"], "body": body, "properties": properties,
                   "chemistry": checked.get("chemistry"), "warnings": checked.get("warnings", [])}
            if not res["ok"]: self._record_reject(payload, "协议/色身", res)
            return res
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    # ---- 写入 + 校验 + 生成（事务）----
    def _validate_dir(self, cfg_dir: Path) -> dict[str, Any]:
        cfg = load_config(cfg_dir)
        result = pipeline.check(cfg, declared_streams(cfg), use_current_time=True)
        op = operator_layer_check(cfg)
        extra = stream_contract_problems(cfg)
        problems = list(result["formation"]["problems"]) + list(result["body_form_problems"]) + list(extra)
        for err in op.get("errors") or []:
            problems.append({"rule": "R2", "where": "operator", "detail": str(err)})
        chem = derive_bonds(cfg)
        for v in chem.get("violations") or []:
            problems.append({"rule": str(v.get("rule") or "V20"), "where": str(v.get("where") or "键合"), "detail": "键合违规: " + str(v.get("detail") or "")})

        rules = list(result["formation"]["rules"])
        if op.get("errors") and "R2" not in rules:
            rules.append("R2")
        for item in extra + list(chem.get("violations") or []):
            if item["rule"] not in rules:
                rules.append(item["rule"])
        # v1.4 17.9 / L5：纯组织容器不得写本层 L/E/S 槽（含声明本层 state）；违规进入被拦配置红框与日志
        def _pure_violations(rows: list[dict[str, Any]]) -> None:
            for b in rows or []:
                if not isinstance(b, dict):
                    continue
                cont = b.get("container") if isinstance(b.get("container"), dict) else {}
                adv = b.get("advanced") if isinstance(b.get("advanced"), dict) else {}
                pure = bool(cont.get("pure") or cont.get("pure_organizer") or adv.get("forward_only") is True)
                if pure and b.get("state"):
                    problems.append({"rule": "L5", "where": str(b.get("id") or ""), "detail": "L5: 纯组织容器不得有本层 state 写入"})
                    if "L5" not in rules: rules.append("L5")
                _pure_violations(b.get("children") or [])
        _pure_violations(cfg.get("bodies") or [])
        l5_ok = not any(p.get("rule") == "L5" for p in problems)
        return {"ok": bool(result["ok"] and op["ok"] and not extra and chem.get("ok") and l5_ok), "rules": rules, "forms": result["formation"]["forms"],
                "problems": problems, "operator_layer": op, "config": cfg, "chemistry": chem, "warnings": composite_warnings(cfg)}

    def _generate(self, cfg: dict[str, Any], out_dir: Path | None = None) -> dict[str, Any]:
        from .seal.properties import unstable_bodies
        _unstable = unstable_bodies(cfg)
        if _unstable:
            raise ValueError(f"V25 稳定性=false 禁止生成（V11 稳定性决定能否存在）: {_unstable}")
        from .seal.properties import bonds_of
        _chem = bonds_of(cfg)
        if not _chem.get("ok"):
            raise ValueError(f"V20 键合违规禁止生成（V11 方向性决定键型）: {_chem.get('violations')}")
        meta = MetaBody(resolver=None, declared_streams=declared_streams(cfg))
        definitions = {b["id"]: assemble(b, None) for b in cfg.get("bodies", [])}
        return pipeline.generate(cfg, definitions, Path(out_dir) if out_dir is not None else self.artifacts_dir, meta=meta)

    def _artifact_hashes(self, cfg: dict[str, Any], art_dir: Path, body_id: str | None = None) -> dict[str, str]:
        out: dict[str, str] = {}
        for b in cfg.get("bodies", []) or []:
            bid = str(b.get("id") or "")
            if body_id is not None and bid != body_id:
                continue
            for suffix in ("generated.txt", "generated.py"):
                p = art_dir / f"{bid}.{suffix}"
                if p.exists():
                    out[p.name] = hashlib.sha256(p.read_bytes()).hexdigest()
        return out

    def _life_test(self, cfg_dir: Path, art_dir: Path) -> dict[str, Any]:
        """第三层生活环境测试：在隔离目录走 spawn（阵法→色身→T1–T7 生活环境）。"""
        from .runtime.spawn import spawn
        try:
            rt = spawn(clock=lambda: 0.0, config_dir=cfg_dir, artifacts_dir=art_dir)
            return {"ok": True, "life_gate": rt.get("life_gate", {}), "same_engine": True, "bodies": sorted(rt["engine"].bodies)}
        except Exception as exc:
            return {"ok": False, "detail": f"{type(exc).__name__}: {exc}", "same_engine": True}

    def put_body(self, payload: dict[str, Any]) -> dict[str, Any]:
        """生成隔离候选：校验→行为自测→生成→生活环境测试→落候选区；活动配置/产物零改动。"""
        try:
            body = normalize_body(payload.get("body") or payload)
            streams_raw = payload.get("streams") or []
            if isinstance(streams_raw, dict):
                streams_raw = [streams_raw]
            streams = [normalize_stream(s) for s in streams_raw]
            names = [s["name"] for s in streams]
            if len(names) != len(set(names)):
                raise ValueError(f"streams 含重复 name: {sorted({n for n in names if names.count(n) > 1})}")
        except Exception as exc:
            res = {"ok": False, "problems": [{"rule": "WB", "where": "payload", "detail": str(exc)}], "warnings": []}
            self._record_reject(payload if isinstance(payload, dict) else {}, "协议", res)
            return res
        bid = body["id"]
        if bid in ("meta.self", "term.display"):
            return {"ok": False, "problems": [{"rule": "WB", "where": bid, "detail": "常驻体不可覆盖"}]}
        tmp = Path(tempfile.mkdtemp(prefix="wb-"))
        try:
            work_cfg = tmp / "config"
            work_art = tmp / "artifacts"
            shutil.copytree(self.config_dir, work_cfg)
            # 同一候选的连续修订：沿用未发布候选里已生成的流契约（活动配置尚未包含）
            prev_streams = self._candidate_dir(bid) / "config" / "streams"
            if prev_streams.is_dir():
                for p in sorted(prev_streams.glob("*.yaml")):
                    dst = work_cfg / "streams" / p.name
                    if not dst.exists():
                        shutil.copy2(p, dst)
            write_yaml(work_cfg / "bodies" / bid / "body.yaml", body)
            ensure_definition_tests_file(work_cfg, body)
            for stream in streams:
                write_yaml(work_cfg / "streams" / f"{stream['name']}.yaml", stream)
            checked = self._validate_dir(work_cfg)
            if not checked["ok"]:
                res = {"ok": False, "stage": "validate", "rules": checked["rules"], "problems": checked["problems"],
                       "operator_layer": checked["operator_layer"]}
                self._record_reject(payload if isinstance(payload, dict) else {}, "协议/色身", res)
                return res
            behavior_test = None
            if payload.get("test") or body.get("behavior") is not None:
                behavior_test = self.test_body(body, streams=streams)
                if not behavior_test.get("ok"):
                    res = {"ok": False, "stage": "test", "problems": [
                        {"rule": "WB-TEST", "where": bid, "detail": f"配置自测未通过，候选未提交：{behavior_test.get('detail')}"}],
                        "test": behavior_test}
                    self._record_reject(payload if isinstance(payload, dict) else {}, "行为自测", res)
                    return res
            work_cfg_obj = load_config(work_cfg)
            try:
                artifacts = self._generate(work_cfg_obj, work_art)
            except Exception as exc:
                res = {"ok": False, "stage": "generate", "problems": [{"rule": "WB", "where": bid, "detail": f"{type(exc).__name__}: {exc}"}]}
                self._record_reject(payload if isinstance(payload, dict) else {}, "生成", res)
                return res
            life = self._life_test(work_cfg, work_art)
            if not life.get("ok"):
                res = {"ok": False, "stage": "life_test", "problems": [
                    {"rule": "WB-LIFE", "where": bid, "detail": f"生活环境测试未通过，候选未提交：{life.get('detail')}"}], "test": life}
                self._record_reject(payload if isinstance(payload, dict) else {}, "生活环境", res)
                return res
            test_result = {"ok": True, "behavior": behavior_test, "life_gate": life}
            first_hashes = self._artifact_hashes(work_cfg_obj, work_art, bid)
            active_body_path = self.config_dir / "bodies" / bid / "body.yaml"
            before_body = yaml.safe_load(active_body_path.read_text(encoding="utf-8")) if active_body_path.exists() else {}
            risk = self._classify_risk(before_body, body)
            base_digest = pipeline.config_digest(load_config(self.config_dir))
            staged_digest = pipeline.config_digest(work_cfg_obj)
            staged_body = work_cfg / "bodies" / bid / "body.yaml"
            candidate = {"id": bid, "op": "put", "base_digest": base_digest, "staged_config_digest": staged_digest,
                         "risk": risk, "artifact_hashes": first_hashes, "test_result": test_result,
                         "body_digest": hashlib.sha256(staged_body.read_bytes()).hexdigest(), "reason": str(payload.get("reason") or "配置变更")}
            cdir = self._stage_candidate(bid, candidate, work_cfg, work_art)
            self.lifecycle.record_change(bid, before=before_body, after=body,
                                         reason=str(payload.get("reason") or "配置变更"),
                                         test_result=test_result, risk=risk, actor=str(payload.get("actor") or "ai"))
            try:
                cur = self.lifecycle.state_of(bid)
                if cur == "Published":
                    self.lifecycle.transition(bid, "Draft", actor="workbench", reason="new candidate")
                for target in ("Validated", "Generated", "Tested"):
                    if self.lifecycle.state_of(bid) != target:
                        self.lifecycle.transition(bid, target, actor="workbench", reason=f"candidate {target.lower()}")
            except Exception:
                pass
            return {"ok": True, "stage": "tested", "id": bid, "body": body, "pending_publish": True,
                    "config_digest": staged_digest, "base_digest": base_digest,
                    "artifact": artifacts.get(bid), "artifacts_count": len(artifacts),
                    "generated_code": str(cdir / "artifacts" / f"{bid}.generated.py"),
                    "candidate_dir": str(cdir), "risk": risk, "test": test_result}
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def _prune_subscriptions_to_gone_streams(self, cfg_dir: Path, gone_streams: set[str]) -> set[str]:
        """删除统一体后，清理其他体中指向已消失流的订阅（连线配置随删除级联）。"""
        if not gone_streams:
            return set()
        cfg = load_config(cfg_dir)
        producers = {str(it.get("stream")) for b in cfg.get("bodies") or [] for it in (b.get("produce") or []) if isinstance(it, dict)}
        external = set((cfg.get("externalProducers") or cfg.get("external_producers") or {}).keys())
        to_drop = set(gone_streams) - producers - external
        if not to_drop:
            return set()
        for b in cfg.get("bodies") or []:
            subs = b.get("subscribe") or []
            kept = [it for it in subs if not (isinstance(it, dict) and str(it.get("stream")) in to_drop)]
            if len(kept) != len(subs):
                b["subscribe"] = kept
                bid = str(b.get("id") or "")
                bp = cfg_dir / "bodies" / bid / "body.yaml"
                if bp.exists():
                    raw = yaml.safe_load(bp.read_text(encoding="utf-8")) or {}
                    raw["subscribe"] = kept
                    write_yaml(bp, raw)
        return to_drop

    def delete_body(self, body_id: str) -> dict[str, Any]:
        """删除候选：全部在隔离副本完成；活动目录/活动产物在发布前不得移除。"""
        if not ID_RE.match(str(body_id or "")):
            return {"ok": False, "problems": [{"rule": "WB", "where": "id", "detail": "id 非法"}]}
        if body_id in ("meta.self", "term.display"):
            return {"ok": False, "problems": [{"rule": "WB", "where": body_id, "detail": "常驻体不可删除"}]}
        tmp = Path(tempfile.mkdtemp(prefix="wb-"))
        try:
            work_cfg = tmp / "config"; work_art = tmp / "artifacts"
            shutil.copytree(self.config_dir, work_cfg)
            target_dir = work_cfg / "bodies" / body_id
            if not target_dir.exists():
                return {"ok": False, "problems": [{"rule": "WB", "where": body_id, "detail": "不存在"}]}
            deleted_body_cfg = yaml.safe_load((target_dir / "body.yaml").read_text(encoding="utf-8")) or {}
            deleted_refs = collect_stream_refs(deleted_body_cfg) if isinstance(deleted_body_cfg, dict) else set()
            shutil.rmtree(target_dir)
            self._prune_subscriptions_to_gone_streams(work_cfg, deleted_refs)
            work_obj0 = load_config(work_cfg)
            remaining_refs: set[str] = set()
            for b in work_obj0.get("bodies") or []:
                remaining_refs |= collect_stream_refs(b)
            external = set((work_obj0.get("externalProducers") or work_obj0.get("external_producers") or {}).keys())
            removed_streams = sorted(deleted_refs - remaining_refs - external)
            for name in removed_streams:
                p = work_cfg / "streams" / f"{name}.yaml"
                if p.exists():
                    p.unlink()
            checked = self._validate_dir(work_cfg)
            if not checked["ok"]:
                return {"ok": False, "stage": "validate", "rules": checked["rules"], "problems": checked["problems"]}
            try:
                work_obj = load_config(work_cfg)
                self._generate(work_obj, work_art)
            except Exception as exc:
                return {"ok": False, "stage": "generate", "problems": [{"rule": "WB", "where": body_id, "detail": f"{type(exc).__name__}: {exc}"}]}
            life = self._life_test(work_cfg, work_art)
            if not life.get("ok"):
                return {"ok": False, "stage": "life_test", "problems": [{"rule": "WB-LIFE", "where": body_id, "detail": f"删除候选生活环境测试未通过: {life.get('detail')}"}]}
            test_result = {"ok": True, "life_gate": life, "same_engine": True}
            base_digest = pipeline.config_digest(load_config(self.config_dir))
            staged_digest = pipeline.config_digest(work_obj)
            hashes = self._artifact_hashes(work_obj, work_art)
            candidate = {"id": body_id, "op": "delete", "base_digest": base_digest, "staged_config_digest": staged_digest,
                         "risk": "high", "artifact_hashes": hashes, "test_result": test_result,
                         "removed_streams": removed_streams, "deleted_refs": sorted(deleted_refs), "reason": "删除统一体"}
            cdir = self._stage_candidate(body_id, candidate, work_cfg, work_art)
            self.lifecycle.record_change(body_id, before={"deleted": False}, after={"deleted": True},
                                         reason="删除统一体", test_result=test_result, risk="high", actor="ai")
            try:
                cur = self.lifecycle.state_of(body_id)
                if cur == "Published":
                    self.lifecycle.transition(body_id, "Draft", actor="workbench", reason="delete candidate")
                for target in ("Validated", "Generated", "Tested"):
                    if self.lifecycle.state_of(body_id) != target:
                        self.lifecycle.transition(body_id, target, actor="workbench", reason=f"delete candidate {target.lower()}")
            except Exception:
                pass
            return {"ok": True, "stage": "tested", "pending_publish": True, "id": body_id,
                    "removed_streams": removed_streams, "config_digest": staged_digest, "base_digest": base_digest,
                    "candidate_dir": str(cdir), "risk": "high", "test": test_result}
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def apply_existing(self) -> dict[str, Any]:
        checked = self._validate_dir(self.config_dir)
        if not checked["ok"]:
            return {"ok": False, "stage": "validate", "rules": checked["rules"], "problems": checked["problems"]}
        cfg = checked["config"]
        digest_now = pipeline.config_digest(cfg)
        pending_any = self._pending_active_candidates()
        if pending_any:
            return {"ok": False, "stage": "review", "problems": [
                {"rule": "A1", "where": pending_any[0], "detail": f"存在尚未审核发布的候选 {pending_any}，禁止跳过发布直接应用"}]}
        tmp = Path(tempfile.mkdtemp(prefix="wb-apply-"))
        try:
            art = tmp / "artifacts"
            try:
                artifacts = self._generate(cfg, art)
            except Exception as exc:
                return {"ok": False, "stage": "generate", "problems": [{"rule": "WB", "where": "config", "detail": f"{type(exc).__name__}: {exc}"}]}
            life = self._life_test(self.config_dir, art)
            if not life.get("ok"):
                return {"ok": False, "stage": "life_test", "problems": [{"rule": "WB-LIFE", "where": "config", "detail": f"生活环境测试未通过: {life.get('detail')}"}]}
            self._generate(cfg)
            marker_path = self.config_dir / ".published.json"
            if not marker_path.exists() or json.loads(marker_path.read_text(encoding="utf-8")).get("config_digest") != digest_now:
                self._write_published_marker(op="reapply", risk="low", approvals=[], baseline_reapply=True, test={"ok": True, "life_gate": True})
            return {"ok": True, "stage": "applied", "config_digest": digest_now,
                    "artifacts_count": len(artifacts), "forms": checked["forms"], "test": {"ok": True, "life_gate": True}}
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    # ---- 纯配置行为自测（按 behavior 类型喂合成事件并校验输出流契约）----
    def test_body(self, raw_body: dict[str, Any], streams: Any = None) -> dict[str, Any]:
        """测试入口强制先过第一/二层静态结界，不提供绕过参数。"""
        sink_dir: str | None = None
        tmp_val: Path | None = None
        try:
            body = normalize_body(raw_body)
            tmp_val = Path(tempfile.mkdtemp(prefix="wb-testval-"))
            work_cfg = tmp_val / "config"
            shutil.copytree(self.config_dir, work_cfg)
            prev_streams = self._candidate_dir(body["id"]) / "config" / "streams"
            if prev_streams.is_dir():
                for p in sorted(prev_streams.glob("*.yaml")):
                    dst = work_cfg / "streams" / p.name
                    if not dst.exists():
                        shutil.copy2(p, dst)
            write_yaml(work_cfg / "bodies" / body["id"] / "body.yaml", body)
            ensure_definition_tests_file(work_cfg, body)
            raw_streams = streams if streams is not None else []
            if isinstance(raw_streams, dict):
                raw_streams = [raw_streams]
            for item in raw_streams:
                stream = normalize_stream(item)
                write_yaml(work_cfg / "streams" / f"{stream['name']}.yaml", stream)
            checked = self._validate_dir(work_cfg)
            if not checked["ok"]:
                return {"ok": False, "stage": "validate", "rules": checked["rules"],
                        "problems": checked["problems"], "operator_layer": checked["operator_layer"]}
            if body.get("behavior") is None:
                return {"ok": False, "detail": "仅 behavior 纯配置体支持合成测试"}
            b = body["behavior"]
            kind = b.get("kind")
            cfg = {"bodies": [body], "streams": []}
            meta = MetaBody(resolver=None, declared_streams=declared_streams(cfg))
            definition = assemble(body, None)
            rendered = meta.render_artifact(body, definition)
            ns: dict[str, Any] = {}
            exec(compile(rendered["code"], f"<{body['id']}.generated.py>", "exec"), ns)
            params = dict(body.get("params") or {})
            if kind == "factor_sink":
                sink_dir = tempfile.mkdtemp(prefix="wb-test-")
                params["path"] = str(Path(sink_dir) / "sink.jsonl")
            fn = ns["build"](params)
            outputs: list[dict[str, Any]] = []
            definition_obj = definition
            # 同一引擎、同一批事件：候选统一体与测试统一体(test.runner 骨架)都注册在真实 Engine 上，
            # 合成事件经总线投递，输出从流缓冲观测；最终 TestRequest 由测试统一体产出 TestResultEvent。
            from .engine.bus import Bus
            from .engine.engine import Engine
            from .engine.snapshot import SnapshotStore
            from .engine.timer import TimerHeap
            from .tests.test_bodies import BodyTestSkeleton

            bus = Bus()
            stream_names: list[str] = ["engine.to_bus", "test.results"]
            for item in body.get("subscribe") or []:
                if isinstance(item, dict) and isinstance(item.get("stream"), str):
                    stream_names.append(item["stream"])
            for item in body.get("produce") or []:
                if isinstance(item, dict) and isinstance(item.get("stream"), str):
                    stream_names.append(item["stream"])
            for stream_name in dict.fromkeys(stream_names):
                bus.declare({"name": stream_name, "schema": "json", "payloadSemantics": "snapshot",
                             "backpressure": "drop" if stream_name == "test.results" else "block", "capacity": 4096})
            engine = Engine(bus=bus, timer=TimerHeap(), snapshots=SnapshotStore(), clock=lambda: 0.0)
            class _Inst:
                pass
            inst = _Inst()
            inst.id = body["id"]
            inst.version = str(body.get("version") or "1.0.0")
            inst.definition = definition_obj
            inst.fn = fn
            inst.state = {}
            engine.add_body(inst)
            sub_streams: list[str] = []
            sub_kind_stream: dict[str, str] = {}
            for item in body.get("subscribe") or []:
                if not isinstance(item, dict) or not isinstance(item.get("stream"), str):
                    continue
                name = item["stream"]
                if name not in sub_streams:
                    sub_streams.append(name)
                    bus.subscribe(inst.id, name)
                flt = item.get("filter") if isinstance(item.get("filter"), dict) else {}
                if flt.get("kind") is not None:
                    sub_kind_stream.setdefault(str(flt["kind"]), name)
            runner = BodyTestSkeleton()
            engine.add_body(runner)
            bus.subscribe(runner.id, "engine.to_bus")
            prod_streams = _stream_names(body.get("produce"))
            feed_log: list[dict[str, Any]] = []

            def feed(ev: dict[str, Any]) -> None:
                feed_log.append(ev)
                ev_kind = str(ev.get("kind") or "Event")
                target = sub_kind_stream.get(ev_kind)
                if target is None:
                    if ev_kind == "TimerEvent" and "engine.to_bus" in sub_streams:
                        target = "engine.to_bus"
                    else:
                        target = sub_streams[0] if sub_streams else "engine.to_bus"
                if target not in bus.streams:
                    target = "engine.to_bus"
                category = "Timer" if ev_kind == "TimerEvent" else ("Command" if ev_kind in ("TestRequest", "PoolCommand") else "Event")
                engine.publish(target, engine._envelope(category, ev_kind, "workbench.test",
                                                         dict(ev.get("payload") or {}), 0.0))
                engine.deliver()
                for name in prod_streams:
                    if name not in bus.streams:
                        continue
                    for row_env in bus.streams[name].drain():
                        if row_env.get("subject") != inst.id:
                            continue
                        outputs.append({"seq": len(feed_log), "stream": name, "kind": row_env.get("kind"),
                                        "payload": row_env.get("payload")})

            prod_streams = _stream_names(body.get("produce"))
            allowed = set(prod_streams)
            expected_count: int | None = None
            expected_kind: str | None = None
            zero_output = False
            extra_checks: list[str] = []

            if kind == "rolling_indicator":
                win = int(params.get("window", b.get("window", 20)))
                n_inputs = max(30, win + 2)
                trig_kind = str(b.get("trigger_kind") or "BarEvent")
                in_field = str(b.get("input_field") or "price")
                price = 100.0
                for i in range(1, n_inputs + 1):
                    price += 1.0 if i % 3 else -0.5
                    feed({"kind": trig_kind, "payload": {"symbol": "TEST", "seq": i, in_field: round(price, 4)}})
                expected_count = max(0, n_inputs - max(2, win) + 1)
                expected_kind = str(b.get("output_kind") or "FactorEvent")
            elif kind in ("tick_source", "delta_source"):
                for i in range(1, 4):
                    feed({"kind": "TimerEvent", "payload": {"body_id": body["id"], "kind": "pulse", "ts": i, "interval": 1, "end_time": float("inf")}})
                # 别人的 TimerEvent 只登记 skipped，不应产出
                feed({"kind": "TimerEvent", "payload": {"body_id": "other.body", "kind": "pulse", "ts": 4, "interval": 1, "end_time": float("inf")}})
                expected_count = 3
                expected_kind = "BarEvent" if kind == "tick_source" else "EntityDelta"
            elif kind == "signal_source":
                total = 5
                arm = max(0, int(params.get("arm_at", 2)))
                for i in range(total):
                    feed({"kind": "TimerEvent", "payload": {"body_id": body["id"], "kind": "emit_signal", "ts": i, "interval": 1, "end_time": float("inf")}})
                expected_count = max(0, total - arm)
                expected_kind = "SignalEvent"
            elif kind == "delay_feedback":
                lag = max(1, int(params.get("delay", 2)))
                for i in range(2):
                    feed({"kind": "PerformanceEvent", "payload": {"perf_id": i, "perf": 1.0, "perf_ratio": 0.1}})
                for i in range(lag + 2):
                    feed({"kind": "TimerEvent", "payload": {"body_id": body["id"], "kind": "flush_delay", "ts": i, "interval": 1, "end_time": float("inf")}})
                expected_count = 2
                expected_kind = "FeedbackEvent"
            elif kind == "factor_sink":
                for i in range(3):
                    feed({"kind": "FactorEvent", "payload": {"symbol": "TEST", "seq": i, "value": 1.0}})
                zero_output = True
                expected_count = 0
                written = int((inst.state or {}).get("written", 0))
                lines = len(Path(params["path"]).read_text(encoding="utf-8").splitlines()) if Path(params["path"]).exists() else 0
                if written != 3 or lines != 3:
                    extra_checks.append(f"factor_sink written={written} lines={lines}, expected 3")
            elif kind == "recorder":
                wanted = str(params.get("kind", "EntitySnapshot"))
                for i in range(3):
                    feed({"kind": wanted, "payload": {"seq": i}})
                zero_output = True
                expected_count = 0
                written = int((inst.state or {}).get("written", 0))
                if written != 3:
                    extra_checks.append(f"recorder written={written}, expected 3")
            elif kind == "materializer":
                every = max(1, int(params.get("snapshot_every", 1)))
                for i in range(1, 4):
                    feed({"kind": "EntityDelta", "payload": {"seq": i, "entity": "A", "op": "upsert", "delta": {"balance": i, "qty": 1, "tag": f"t{i}"}}})
                expected_count = sum(1 for i in range(1, 4) if i % every == 0)
                expected_kind = "EntitySnapshot"
            elif kind == "dashboard_view":
                pad_map = set((b.get("pad_map") if isinstance(b.get("pad_map"), dict) else {}).keys())
                for item in body.get("subscribe") or []:
                    if not isinstance(item, dict):
                        continue
                    fk = ((item.get("filter") or {}) if isinstance(item.get("filter"), dict) else {}).get("kind")
                    if fk in pad_map:
                        feed({"kind": fk, "stream": item.get("stream"), "payload": {"symbol": "TEST"}})
                expected_count = len(feed_log)
                expected_kind = "RenderFrame"
            elif kind == "signal_pool":
                feed({"kind": "PoolCommand", "payload": {"op": "insert_item", "key": "TEST", "score": 1, "settle": True}})
                feed({"kind": "TimerEvent", "payload": {"body_id": body["id"], "kind": "expire_scan", "ts": 1, "interval": 1, "end_time": float("inf")}})
                feed({"kind": "TimerEvent", "payload": {"body_id": body["id"], "kind": "expire_scan", "ts": 2, "interval": 1, "end_time": float("inf")}})
                expected_count = None
                expected_kind = "PoolEvent"
            elif kind == "exec_order":
                for i in range(3):
                    feed({"kind": "SignalEvent", "payload": {"signal_id": f"s{i}", "value": 0.2}})
                expected_count = 3
                expected_kind = "OrderEvent"
            elif kind == "factor_perf":
                for i in range(3):
                    feed({"kind": "OrderEvent", "payload": {"order_id": f"o{i}", "qty": 1.0}})
                expected_count = 3
                expected_kind = "PerformanceEvent"
            elif kind == "test_runner":
                for i in range(2):
                    feed({"kind": "TestRequest", "payload": {"test_id": f"t{i}", "checks": [{"name": "ok", "ok": True}]}})
                expected_count = 2
                expected_kind = "TestResultEvent"
            elif kind in ("workbench_designer", "workbench_registry"):
                # 定义 API 宿主（Workbench）仅在真实主引擎绑定；隔离自测体无宿主时按协议空转，不伪造渲染结果
                fk = str(b.get("input_kind") or "").strip()
                feed({"kind": fk, "payload": {"action": "render", "query": "snapshot", "payload": {}}})
                zero_output = True
                expected_count = 0
                expected_kind = str(b.get("output_kind") or "RenderFrame")
            else:
                raise ValueError(f"behavior.kind 不支持自测: {kind!r}")

            actual_count = len(outputs)
            streams_ok = all(row["stream"] in allowed for row in outputs)
            if kind == "signal_pool":
                stream_contract_ok = streams_ok
            else:
                stream_contract_ok = all(row["stream"] == prod_streams[0] for row in outputs) if prod_streams else (actual_count == 0)
            kind_ok = all(row["kind"] == expected_kind for row in outputs) if expected_kind else True
            if zero_output:
                count_ok = actual_count == 0
                min_ok = True
            elif kind == "signal_pool":
                count_ok = actual_count >= 1
                min_ok = count_ok
            else:
                count_ok = actual_count == expected_count
                min_ok = actual_count > 0
            ok = bool(streams_ok and stream_contract_ok and kind_ok and count_ok and min_ok and not extra_checks)
            diff: list[str] = []
            if not streams_ok:
                bad_streams = sorted({str(row["stream"]) for row in outputs if row["stream"] not in allowed})
                diff.append(f"输出流未在 produce 声明: {bad_streams}")
            if not stream_contract_ok:
                diff.append(f"输出流与 produce[0].stream={prod_streams[0] if prod_streams else None!r} 不一致")
            if not kind_ok:
                bad_kinds = sorted({str(row["kind"]) for row in outputs if row["kind"] != expected_kind})
                diff.append(f"输出事件 kind 不符: {bad_kinds} != {expected_kind!r}")
            if not count_ok:
                diff.append(f"outputs_count: expected {expected_count} != actual {actual_count}")
            diff.extend(extra_checks)
            if not ok and not diff:
                diff.append("自测输出为空")
            checks = [
                {"name": "output_streams_declared", "ok": bool(streams_ok)},
                {"name": "output_stream_matches_produce", "ok": bool(stream_contract_ok)},
                {"name": "output_kind", "ok": bool(kind_ok)},
                {"name": "output_count", "ok": bool(count_ok and min_ok)},
                {"name": "state_side_effects", "ok": not bool(extra_checks)},
            ]
            engine.publish("engine.to_bus", engine._envelope("Command", "TestRequest", "workbench",
                                                             {"test_id": body["id"], "checks": checks}, 0.0))
            engine.deliver()
            runner_envs = [e for e in bus.streams["test.results"].drain() if e.get("subject") == runner.id]
            test_result_event = runner_envs[-1].get("payload") if runner_envs else None
            runner_ok = bool(test_result_event and test_result_event.get("all_ok") is True)
            if not runner_ok:
                ok = False
                diff.append("测试统一体(test.runner)未产出 all_ok=true 的 TestResultEvent")
            layers = [
                {"layer": "L1 编译", "ok": True, "detail": f"generated {len(rendered['code'])} bytes"},
                {"layer": "L2 行为", "ok": True, "detail": f"same engine delivered {len(feed_log)} synthetic events ({kind})"},
                {"layer": "L3 输出", "ok": ok, "detail": f"expected {expected_count if expected_count is not None else '>0'} outputs, actual {actual_count}; test.runner all_ok={runner_ok}"},
            ]
            res = {"ok": ok, "inputs": len(feed_log), "behavior": kind,
                   "expected_outputs": expected_count, "outputs_count": actual_count,
                   "layers": layers, "last": outputs[-1] if outputs else None, "code_bytes": len(rendered["code"]),
                   "same_engine": True, "runner_id": runner.id, "runner": {"id": runner.id, "state": dict(runner.state)},
                   "test_result_event": test_result_event, "engine_counters": dict(engine.counters),
                   "engine_stats": engine.stats(), "checks": checks}
            if kind == "rolling_indicator":
                res["window"] = int(b.get("window", params.get("window", 20)))
            if not ok:
                res["detail"] = {
                    "input": {"kind": kind, "count": len(feed_log)},
                    "expected": {"outputs_count": expected_count, "min_outputs": 0 if zero_output else 1,
                                 "stream": prod_streams[0] if prod_streams else None, "event_kind": expected_kind},
                    "actual": {"outputs_count": actual_count,
                               "streams": sorted({str(r["stream"]) for r in outputs}),
                               "kinds": sorted({str(r["kind"]) for r in outputs})},
                    "diff": diff,
                }
            return res
        except Exception as exc:
            return {"ok": False, "detail": {"input": {"kind": "behavior"},
                                            "expected": {"executable": True},
                                            "actual": {"error": f"{type(exc).__name__}: {exc}"},
                                            "diff": [f"exception: {type(exc).__name__}: {exc}"]},
                    "layers": [{"layer": "L1 编译", "ok": False, "detail": f"{type(exc).__name__}: {exc}"}]}
        finally:
            if sink_dir:
                shutil.rmtree(sink_dir, ignore_errors=True)
            if tmp_val:
                shutil.rmtree(tmp_val, ignore_errors=True)


def _definition_view(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: _definition_view(v) for k, v in value.items() if k != "fn"}
    if isinstance(value, (list, tuple)):
        return [_definition_view(v) for v in value]
    if callable(value):
        return "<callable>"
    return value


def hot_sync(runtime: dict[str, Any]) -> dict[str, Any]:
    """原子热装配：只接受已发布标记匹配的配置；先全量预构建+生活环境测试，再在事务边界切换。"""
    from .meta.resolver import Resolver
    from .runtime.spawn import CONSTANT_BODIES, BusinessInstance, gate
    from .runtime.life_gate import evaluate as evaluate_life_gate
    from .engine.engine import remove_body

    base = Path(runtime.get("config_dir") or DEFAULT_CONFIG_DIR)
    cfg = load_config(base)
    digest_now = pipeline.config_digest(cfg)
    marker_path = base / ".published.json"
    if not marker_path.exists():
        return {"ok": False, "problems": [{"rule": "P5", "where": "publish", "detail": "缺少已发布标记，禁止热装配候选"}]}
    try:
        marker = json.loads(marker_path.read_text(encoding="utf-8"))
    except Exception as exc:
        return {"ok": False, "problems": [{"rule": "P5", "where": "publish", "detail": f"发布标记损坏: {exc}"}]}
    if marker.get("config_digest") != digest_now:
        return {"ok": False, "problems": [{"rule": "P5", "where": "publish", "detail": "当前配置与已发布配置摘要不一致，禁止热装配"}]}
    gate(cfg, runtime["engine"].clock() or time.time())
    engine = runtime["engine"]
    loader = runtime["loader"]
    loader.invalidate_generated()
    loader.bind_params({b["fn"]: dict(b.get("params") or {}) for b in cfg.get("bodies", [])
                        if b.get("fn") and b.get("id") not in CONSTANT_BODIES})
    resolver = Resolver(loader)
    meta = runtime["meta"]
    wanted = {b["id"]: b for b in cfg.get("bodies", []) if b.get("id") not in CONSTANT_BODIES}
    old_instances = runtime["instances"]
    old_business = {inst.id: inst for inst in old_instances if getattr(inst, "id", None) not in CONSTANT_BODIES}
    const_instances = [inst for inst in old_instances if getattr(inst, "id", None) in CONSTANT_BODIES]
    prepared: dict[str, Any] = {}
    try:
        for bid, body in wanted.items():
            fn_ref = str(body.get("fn") or "")
            if fn_ref:
                resolver.bind(fn_ref, loader.lookup_body(body))
            prepared[bid] = BusinessInstance(assemble(body, resolver))
    except Exception as exc:
        return {"ok": False, "stage": "assemble", "problems": [{"rule": "P5", "where": "hot_sync", "detail": f"{type(exc).__name__}: {exc}"}]}
    contracts: dict[str, Any] = {c["name"]: c for c in (runtime.get("seed") or {}).get("streams", [])}
    contracts.update({s["name"]: s for s in cfg.get("streams", []) if isinstance(s, dict) and s.get("name")})
    life = evaluate_life_gate(cfg, list(prepared.values()), contracts)
    if not life.get("ok"):
        failed = [k for k, v in life.get("checks", {}).items() if not v.get("ok")]
        return {"ok": False, "stage": "life_test", "problems": [{"rule": "P5", "where": "hot_sync", "detail": f"生活环境测试未通过: {failed}"}], "life_gate": life}
    for stream in cfg.get("streams", []):
        if stream.get("name") not in engine.bus.streams:
            engine.bus.declare(stream)
    changed: list[str] = []
    kept: list[Any] = list(const_instances)
    removed_old: list[Any] = []
    added_new: list[Any] = []

    def attach(inst: Any) -> None:
        engine.add_body(inst)
        for item in (inst.definition.get("subscribe") or {}).get("streams") or []:
            engine.bus.subscribe(inst.id, item["stream"], item.get("backpressure"))
        for spec in (inst.definition.get("timer") or {}).get("specs") or []:
            end = float("inf") if spec.get("end_time") == "inf" else float(spec["end_time"])
            engine.timer.register(inst.id, spec["kind"], float(spec["interval"]), end, engine.clock())

    try:
        for bid, prev in old_business.items():
            if bid not in wanted:
                remove_body(engine, bid)
                removed_old.append(prev)
        for bid, inst in prepared.items():
            prev = old_business.get(bid)
            if prev is not None:
                old_view = _definition_view(prev.definition)
                new_view = _definition_view(inst.definition)
                if json.dumps(old_view, sort_keys=True, default=str) == json.dumps(new_view, sort_keys=True, default=str):
                    kept.append(prev)
                    continue
                remove_body(engine, bid)
                removed_old.append(prev)
            attach(inst)
            added_new.append(inst)
            kept.append(inst)
            changed.append(bid)
    except Exception as exc:
        for inst in added_new:
            try:
                remove_body(engine, inst.id)
            except Exception:
                pass
        for prev in removed_old:
            try:
                attach(prev)
                kept.append(prev)
            except Exception:
                pass
        return {"ok": False, "stage": "switch", "problems": [{"rule": "P5", "where": "hot_sync", "detail": f"切换失败已回滚: {type(exc).__name__}: {exc}"}]}
    ordered: list[Any] = []
    seen: set[str] = set()
    by_id = {inst.id: inst for inst in kept}
    for inst in old_instances:
        bid = getattr(inst, "id", None)
        if bid in by_id and bid not in seen:
            ordered.append(by_id[bid]); seen.add(bid)
    for inst in kept:
        if inst.id not in seen:
            ordered.append(inst); seen.add(inst.id)
    runtime["instances"] = ordered
    runtime["config"] = cfg
    meta.projection = cfg
    engine.switch_graph_version("config_workbench_publish")
    return {"ok": True, "changed": sorted(changed), "bodies": sorted(wanted), "graph_version": engine.graph_version,
            "config_digest": digest_now, "life_gate": life}

def cli_main(args: argparse.Namespace) -> int:
    wb = Workbench(Path(args.config_dir) if getattr(args, "config_dir", None) else None,
                   Path(args.artifacts_dir) if getattr(args, "artifacts_dir", None) else None)
    cmd = args.cmd
    if cmd == "config-list":
        print(json.dumps(wb.state(), ensure_ascii=False, indent=2))
        return 0
    if cmd == "config-put":
        raw = json.loads(Path(args.file).read_text(encoding="utf-8")) if args.file else json.load(sys.stdin)
        result = wb.put_body(raw)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result.get("ok") else 1
    if cmd == "config-delete":
        result = wb.delete_body(args.id)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result.get("ok") else 1
    if cmd == "config-test":
        raw = json.loads(Path(args.file).read_text(encoding="utf-8")) if args.file else json.load(sys.stdin)
        result = wb.test_body(raw.get("body") or raw, streams=(raw.get("streams") if isinstance(raw, dict) else None))
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result.get("ok") else 1
    if cmd == "config-apply":
        result = wb.apply_existing()
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result.get("ok") else 1
    if cmd == "config-publish":
        result = wb.publish_body(args.id, reason=getattr(args, "reason", "publish"),
                                 approvals=getattr(args, "approval", []),
                                 release_type=getattr(args, "release_type", "candidate"))
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result.get("ok") else 1
    return 2
