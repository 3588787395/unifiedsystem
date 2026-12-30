"""UI 可视化两层纯函数（v16.0）+ ui 三阶段同源投影（v17.0 基础契约）。

f_common：元统一体固定继承的 15 个共性元素（C1–C15），不可关。
f_personal：类别模板 Resource 提供的个性插槽，缺模板即拒绝（VIS-TPL-01）。
两层都只依赖配置状态 + 运行时事件；不调用 AI、不读取业务实现内部。
"""
from __future__ import annotations

import copy
import hashlib
import threading
from pathlib import Path
from typing import Any

import yaml

from ..core.compiler import MODULE_KEYS

TEMPLATE_DIR = Path(__file__).resolve().parent.parent / "resources" / "visual_templates"
COMMON_ELEMENTS = (
    ("C1", "卡片外框+标题"), ("C2", "角色标签"), ("C3", "输入端口+in计数"),
    ("C4", "输出端口+out计数"), ("C5", "定时徽标+倒计时"), ("C6", "测试状态点"),
    ("C7", "描述图标"), ("C8", "state摘要容器"), ("C9", "契约图标+效果标签"),
    ("C10", "问题角标"), ("C11", "模块开关灰显"), ("C12", "折叠/展开控件"),
    ("C13", "连线锚点"), ("C14", "快照版本号"), ("C15", "异常红框+⚠"),
)
CONFIG_VISUAL_FIELDS = {
    "id": "C1", "role": "C2", "subscribe": "C3", "produce": "C4", "timer": "C5",
    "test_suite": "C6", "fn": "C9", "state": "C8", "ui": "C1", "children": "C12",
}
STAGES = ("config", "canvas", "runtime")


class VisualTemplateError(ValueError):
    code = "VIS-TPL-01"


_TEMPLATE_CACHE: dict[tuple[Any, ...], dict[str, dict[str, Any]]] = {}
_TEMPLATE_CACHE_MAX = 16
_TEMPLATE_LOCK = threading.RLock()


def _read_template_dir(directory: Path) -> tuple[tuple[Any, ...], list[tuple[Path, bytes]]]:
    files: list[Any] = []
    blobs: list[tuple[Path, bytes]] = []
    for path in sorted(directory.glob("*.yaml")):
        try:
            st = path.stat()
            data = path.read_bytes()
        except OSError:
            continue
        files.append((path.name, st.st_ino, st.st_mtime_ns, st.st_size, hashlib.sha256(data).hexdigest()))
        blobs.append((path, data))
    return (str(directory.resolve()), tuple(files)), blobs


def load_visual_templates(directory: Path = TEMPLATE_DIR) -> dict[str, dict[str, Any]]:
    """按目录文件签名 + 内容 sha256 缓存模板解析；同尺寸同 mtime 改写也重读；缓存有界(16)；返回副本防误改。"""
    d = Path(directory)
    sig, blobs = _read_template_dir(d)
    with _TEMPLATE_LOCK:
        cached = _TEMPLATE_CACHE.get(sig)
    if cached is not None:
        return copy.deepcopy(cached)
    out: dict[str, dict[str, Any]] = {}
    for path, data in blobs:
        try:
            parsed = yaml.safe_load(data.decode("utf-8")) or {}
        except Exception as exc:
            raise ValueError(f"可视化模板 YAML 无法解析: {path.name}: {exc}") from exc
        if isinstance(parsed, dict) and parsed.get("slots"):
            out[path.stem] = parsed
    with _TEMPLATE_LOCK:
        if len(_TEMPLATE_CACHE) >= _TEMPLATE_CACHE_MAX and sig not in _TEMPLATE_CACHE:
            _TEMPLATE_CACHE.pop(next(iter(_TEMPLATE_CACHE)))
        _TEMPLATE_CACHE[sig] = out
    return copy.deepcopy(out)


def template_for(body: dict[str, Any], templates: dict[str, dict[str, Any]] | None = None) -> dict[str, Any]:
    templates = templates if templates is not None else load_visual_templates()
    name = str(body.get("visual_template") or "operator")
    tpl = templates.get(name)
    if not isinstance(tpl, dict):
        raise VisualTemplateError(f"{VisualTemplateError.code}: 缺少可视化模板 {name!r} @ {body.get('id', '<anon>')}")
    return tpl


def f_common(body: dict[str, Any], runtime: dict[str, Any] | None = None,
             problems: list[str] | None = None, ok: bool | None = None) -> dict[str, Any]:
    """元统一体固定的共性层纯函数：产出 C1–C15 全部键，不依赖具体类别/业务。"""
    body = body if isinstance(body, dict) else {}
    runtime = runtime if isinstance(runtime, dict) else {}
    bid = str(body.get("id") or "")
    ui = body.get("ui") if isinstance(body.get("ui"), dict) else {}
    counters = (runtime.get("counters") or {}).get(bid) or {}
    states = (runtime.get("states") or {}).get(bid) or {}
    problems = list(problems or [])
    mine = [p for p in problems if bid and bid in str(p)] or ([] if ok is not False else problems)
    sub = (body.get("subscribe") or [{}])[0] if isinstance(body.get("subscribe"), list) and body.get("subscribe") else {}
    prod = (body.get("produce") or [{}])[0] if isinstance(body.get("produce"), list) and body.get("produce") else {}
    declared_mods = body.get("modules") if isinstance(body.get("modules"), dict) else {}
    mods = {**{k: True for k in MODULE_KEYS}, **declared_mods}
    dim = sorted(k for k, v in mods.items() if v is False)
    timer = body.get("timer") if isinstance(body.get("timer"), list) else []
    test_status = "green" if ok is True else ("red" if mine else ("yellow" if ok is False else "green"))
    return {
        "C1": {"title": str(ui.get("title") or bid or "未命名"), "frame": bool(ui)},
        "C2": {"role": str(body.get("role") or ui.get("role") or "—")},
        "C3": {"stream": (sub or {}).get("stream"), "in": int(counters.get("in", 0))},
        "C4": {"stream": (prod or {}).get("stream"), "out": int(counters.get("out", 0))},
        "C5": {"timers": list(timer), "badge": bool(timer)},
        "C6": {"status": test_status, "suite": list(body.get("test_suite") or [])},
        "C7": {"icon": "⚙", "description": str(body.get("description") or ui.get("description") or "")},
        "C8": {"state": states, "has_state": bool(body.get("state")), "schema": (body.get("state") or {}).get("schema") if isinstance(body.get("state"), dict) else None},
        "C9": {"fn": str(body.get("fn") or "—"), "effects": list(body.get("effects") or [])},
        "C10": {"problems": mine, "count": len(mine)},
        "C11": {"modules": dict(mods), "dimmed": dim},
        "C12": {"children": list(body.get("children") or []), "foldable": bool(body.get("children"))},
        "C13": {"anchors": [((sub or {}).get("stream")), ((prod or {}).get("stream"))]},
        "C14": {"snapshot_version": str(((body.get("state") or {}).get("version") if isinstance(body.get("state"), dict) else None) or body.get("version") or "—")},
        "C15": {"anomaly": bool(mine), "warn": bool(mine), "frame": bool(mine)},
    }


def f_personal(body: dict[str, Any], templates: dict[str, dict[str, Any]] | None = None,
               runtime: dict[str, Any] | None = None) -> dict[str, Any]:
    """个性层纯函数：按模板 slots 填充；缺模板直接拒绝（VIS-TPL-01）。"""
    tpl = template_for(body, templates)
    runtime = runtime if isinstance(runtime, dict) else {}
    bid = str(body.get("id") or "")
    state = (runtime.get("states") or {}).get(bid) or {}
    outputs = [e for e in (runtime.get("outputs") or []) if e.get("subject") == bid]
    params = body.get("params") if isinstance(body.get("params"), dict) else {}
    L = state.get("L") if isinstance(state, dict) else {}
    values = {
        "params": ", ".join(f"{k}={v}" for k, v in sorted(params.items())) or "—",
        "window": {"length": len(L.get("window") or []) if isinstance(L, dict) else 0,
                   "limit": params.get("limit")},
        "last_output": (outputs[-1].get("payload") if outputs else None),
        "timer_seq": [t.get("kind") for t in body.get("timer") or [] if isinstance(t, dict)],
        "cursor": int((runtime.get("counters") or {}).get(bid, {}).get("out", 0)),
        "rate": len(outputs),
        "received": int((runtime.get("counters") or {}).get(bid, {}).get("in", 0)),
        "last_payload": (outputs[-1].get("payload") if outputs else None),
        "phase": state.get("P") if isinstance(state, dict) else {},
        "water": state.get("S") if isinstance(state, dict) else {},
        "queue": state.get("B") if isinstance(state, dict) else {},
        "thumbnail": state.get("V") if isinstance(state, dict) else {},
        "streams": [x.get("stream") for x in body.get("subscribe") or [] if isinstance(x, dict)],
        "tree": {"children": len(body.get("children") or []), "slots": 8},
        "txn": runtime.get("txn_id") or "draft",
    }
    return {"template": tpl["key"], "slots": [{"id": s["id"], "label": s["label"], "value": values.get(s["id"])} for s in tpl["slots"]]}


def build_stages(body: dict[str, Any], templates: dict[str, dict[str, Any]] | None = None,
                 runtime: dict[str, Any] | None = None, problems: list[str] | None = None,
                 ok: bool | None = None) -> dict[str, Any]:
    """同一个 ui 字段的三个阶段（配置/画布/实例）同源投影，结构键一致。"""
    common = f_common(body, runtime, problems, ok)
    personal = f_personal(body, templates, runtime)
    stages: dict[str, Any] = {}
    for stage in STAGES:
        stages[stage] = {
            "ui_source": str((body.get("ui") if isinstance(body.get("ui"), dict) else {}).get("title") or body.get("id")),
            "elements": list(common),
            "common": common,
            "personal": personal,
            "fields": {k: body.get(k) for k in CONFIG_VISUAL_FIELDS if k in body},
        }
    # 配置阶段只显示配置派生，不伪造运行计数；实例阶段保留真实计数/状态
    stages["config"]["common"] = {**common, "C3": {**common["C3"], "in": 0}, "C4": {**common["C4"], "out": 0}, "C8": {**common["C8"], "state": {}}}
    stages["canvas"]["common"] = {**common, "C3": {**common["C3"], "in": 0}, "C4": {**common["C4"], "out": 0}}
    return {"ui_source": str((body.get("ui") if isinstance(body.get("ui"), dict) else {}).get("title") or body.get("id")), "stages": stages}


def check_visual_contracts(cfg: dict[str, Any], templates: dict[str, dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    """校验 ui 必填与可视化模板齐全；返回结构化 Problem（供 ProgramMeta G5）。"""
    templates = templates if templates is not None else load_visual_templates()
    if isinstance(cfg.get("project"), dict) and isinstance(cfg["project"].get("visual_templates"), dict):
        templates = {**templates, **cfg["project"]["visual_templates"]}
    out: list[dict[str, Any]] = []

    def walk(body: Any, where: str) -> None:
        if not isinstance(body, dict):
            return
        mods = body.get("modules") if isinstance(body.get("modules"), dict) else {}
        if mods.get("ui") is not False:
            if not isinstance(body.get("ui"), dict) or not body.get("ui"):
                out.append({"code": "CFG-UI-01", "where": where,
                            "detail": f"{body.get('id')}: ui 必填，不填不生成", "layer": "G5"})
            try:
                template_for(body, templates)
            except VisualTemplateError as exc:
                out.append({"code": "VIS-TPL-01", "where": where, "detail": str(exc), "layer": "G5"})
        for i, child in enumerate(body.get("children") or []):
            walk(child, f"{where}.children[{i}]")

    for i, body in enumerate(cfg.get("bodies") or []):
        walk(body, f"bodies[{i}]")
    return out
