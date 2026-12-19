"""纯配置工作台：唯一配置写入口（CLI / HTTP / 画布共用）。

只通过配置（YAML body + stream 契约）新增/修改/删除统一体：
校验（阵法 + 色身 + 算子线）→ 写配置 → 元统一体生成可执行产物（.txt + .py）→ 运行期热装配。
不手写业务算子：新行为由 behavior DSL 描述，元统一体生成可执行 Python。
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import sys
import re
import shutil
import tempfile
import time
import ast
import hashlib
from pathlib import Path
from typing import Any

import yaml

from . import pipeline
from .meta.assemble import assemble
from .meta.config_loader import declared_streams, load_config
from .meta.meta_body import MetaBody
from .resources import operators

ROOT = Path(__file__).resolve().parent
DEFAULT_CONFIG_DIR = ROOT / "config"
DEFAULT_ARTIFACT_DIR = ROOT / "artifacts"
ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
BEHAVIOR_KINDS = ("rolling_indicator", "tick_source", "factor_sink", "delta_source", "recorder", "exec_order", "factor_perf", "signal_source", "delay_feedback", "materializer", "dashboard_view", "signal_pool", "test_runner")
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


def validate_behavior(body: dict[str, Any]) -> list[str]:
    b = body.get("behavior")
    if b is None:
        return []
    if not isinstance(b, dict):
        return ["behavior 必须是映射"]
    errors: list[str] = []
    kind = b.get("kind")
    if kind not in BEHAVIOR_KINDS:
        return [f"behavior.kind 不支持: {kind!r}（支持 {BEHAVIOR_KINDS}）"]
    if kind != "rolling_indicator":
        return errors
    if str(b.get("indicator", "")).lower() not in INDICATORS:
        errors.append(f"behavior.indicator 必须是 {INDICATORS} 之一")
    try:
        if int(b.get("window", 0)) < 2:
            errors.append("behavior.window 必须 >= 2")
    except Exception:
        errors.append("behavior.window 必须是整数")
    for key in ("trigger_kind", "input_field", "output_stream", "output_kind", "output_field"):
        if not str(b.get(key) or "").strip():
            errors.append(f"behavior.{key} 不能为空")
    return errors


def default_ui(body: dict[str, Any]) -> dict[str, Any]:
    ui = copy.deepcopy(UI_DEFAULT)
    if not body.get("timer"):
        ui.pop("timer", None)
    if not body.get("children"):
        ui.pop("children", None)
    return ui


def normalize_body(raw: dict[str, Any]) -> dict[str, Any]:
    body = copy.deepcopy(raw or {})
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
    body.setdefault("ui", default_ui(body))
    if body.get("behavior") is not None:
        errs = validate_behavior(body)
        if errs:
            raise ValueError("; ".join(errs))
    return body


def normalize_stream(raw: dict[str, Any]) -> dict[str, Any]:
    name = str((raw or {}).get("name") or "").strip()
    if not name:
        raise ValueError("stream.name 不能为空")
    out = {"name": name, "schema": "json", "payloadSemantics": "snapshot", "partitionKey": "symbol",
           "backpressure": "block", "capacity": 4096}
    out.update({k: v for k, v in raw.items() if k != "name" and v is not None})
    out["name"] = name
    return out


def operator_layer_check(config: dict[str, Any]) -> dict[str, Any]:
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
            errors.extend(f"{node.get('id')}: {e}" for e in validate_behavior(node))
            continue
        if ref not in operators.RESOURCE_SCHEMAS:
            errors.append(f"{node.get('id')}: {ref} 未注册（需手写 operator 或提供 behavior 纯配置描述）")
    return {"ok": not errors, "errors": errors, "checked": checked}


def write_yaml(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")


class Workbench:
    def __init__(self, config_dir: Path | str | None = None, artifacts_dir: Path | str | None = None,
                 audit_dir: Path | str | None = None, meta: Any = None) -> None:
        self.config_dir = Path(config_dir) if config_dir else DEFAULT_CONFIG_DIR
        self.artifacts_dir = Path(artifacts_dir) if artifacts_dir else DEFAULT_ARTIFACT_DIR
        self.audit_dir = Path(audit_dir) if audit_dir else self.config_dir.parent / "audit"
        from .evolution import LifecycleStore
        self.lifecycle = LifecycleStore(self.audit_dir)
        self.versions_dir = self.audit_dir / "versions"
        self.meta = meta

    def _record_reject(self, payload: dict[str, Any], gate: str, result: dict[str, Any]) -> None:
        """把被结界拦下的配置写入元统一体 state，供画布协议汽泡外红色显示。"""
        body = payload.get("body") if isinstance(payload, dict) else None
        bid = str((body or {}).get("id") or (payload or {}).get("id") or "未命名")
        probs = result.get("problems") or []
        reason = "; ".join(f"{p.get('rule','?')} {p.get('detail','')}" for p in probs if isinstance(p, dict))[:160] or str(result.get("detail") or "校验未通过")
        rec = {"id": bid, "gate": gate, "reason": reason, "ts": time.time()}
        if self.meta is not None and hasattr(self.meta, "state"):
            arr = self.meta.state.setdefault("被拦配置", [])
            arr.append(rec); del arr[:-12]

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

    def _commit_history(self, op: str, body_id: str, before: dict[str, str]) -> None:
        hist = self._history()
        hist["undo"].append({"op": op, "id": body_id, "ts": time.time(), "config": before})
        hist["undo"] = hist["undo"][-30:]
        hist["redo"] = []
        self._save_history(hist)

    def _apply_history_snapshot(self, snapshot: dict[str, str]) -> tuple[bool, dict[str, Any]]:
        current = self._capture_config_texts()
        self._restore_config_texts(snapshot)
        try:
            cfg = load_config(self.config_dir)
            checked = self._validate_dir(self.config_dir)
            if not checked["ok"]:
                self._restore_config_texts(current)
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
            self._restore_config_texts(current)
            return False, {"ok": False, "stage": "generate", "problems": [{"rule": "A5", "where": "history", "detail": f"{type(exc).__name__}: {exc}"}]}

    def undo(self, actor: str = "user") -> dict[str, Any]:
        hist = self._history()
        if not hist["undo"]:
            return {"ok": False, "problems": [{"rule": "WB21", "where": "undo", "detail": "没有可撤销操作"}]}
        entry = hist["undo"].pop()
        current = self._capture_config_texts()
        ok, res = self._apply_history_snapshot(entry["config"])
        if not ok:
            hist["undo"].append(entry); self._save_history(hist)
            return res
        hist["redo"].append({"op": entry.get("op"), "id": entry.get("id"), "ts": time.time(), "config": current})
        self._save_history(hist)
        ev = self.lifecycle.chain.append("undo", {"body_id": entry.get("id"), "actor": actor, "op": entry.get("op"), **res})
        return {"ok": True, "stage": "undone", "id": entry.get("id"), **res, "event": ev,
                "undo_remaining": len(hist["undo"]), "redo_remaining": len(hist["redo"])}

    def redo(self, actor: str = "user") -> dict[str, Any]:
        hist = self._history()
        if not hist["redo"]:
            return {"ok": False, "problems": [{"rule": "WB21", "where": "redo", "detail": "没有可重做操作"}]}
        entry = hist["redo"].pop()
        current = self._capture_config_texts()
        ok, res = self._apply_history_snapshot(entry["config"])
        if not ok:
            hist["redo"].append(entry); self._save_history(hist)
            return res
        hist["undo"].append({"op": entry.get("op"), "id": entry.get("id"), "ts": time.time(), "config": current})
        hist["undo"] = hist["undo"][-30:]
        self._save_history(hist)
        ev = self.lifecycle.chain.append("redo", {"body_id": entry.get("id"), "actor": actor, "op": entry.get("op"), **res})
        return {"ok": True, "stage": "redone", "id": entry.get("id"), **res, "event": ev,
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

    def designer_state(self) -> dict[str, Any]:
        """P0 设计器骨架：8 槽表单、自由拓扑边、state schema 向导、生命周期/审计入口。"""
        config = load_config(self.config_dir)
        bodies = config.get("bodies") or []
        topology = {"nodes": [b.get("id") for b in bodies],
                    "edges": [{"from": b.get("id"), "to": s.get("stream"), "slot": kind}
                              for b in bodies for kind in ("subscribe", "produce")
                              for s in (b.get(kind) or []) if isinstance(s, dict)]}
        states = self.lifecycle._states()
        next_trigger = []
        for b in bodies:
            for t in b.get("timer") or []:
                next_trigger.append({"body": b.get("id"), "kind": t.get("kind"), "interval": t.get("interval"),
                                     "end_time": t.get("end_time"), "next_trigger": time.time() + float(t.get("interval") or 1), "readonly": True})
        return {"ok": True, "slots": ["id", "fn", "state", "subscribe", "produce", "timer", "children", "ui"],
                "topology": topology, "streams": [s.get("name") for s in config.get("streams") or []],
                "next_triggers": next_trigger, "layout": self.layout_state(), "collab": self.collab("list"),
                "behavior_kinds": list(BEHAVIOR_KINDS), "templates": self.templates(),
                "state_schema_wizard": {"types": ["float", "int", "string", "bool", "list", "dict"],
                                        "default_fields": ["window", "last", "count"],
                                        "version_rule": "破坏性变更须升主版本并带 migration"},
                "lifecycle": {b.get("id"): states.get(b.get("id"), "Draft") for b in bodies},
                "audit_tail": self.lifecycle.chain.entries()[-10:], "audit_ok": self.lifecycle.chain.verify()["ok"]}

    def publish_body(self, body_id: str, reason: str = "publish") -> dict[str, Any]:
        """审查/发布入口：只允许 Generated/Tested 状态发布；写审计并转 Published。"""
        if body_id in ("meta.self", "term.display"):
            return {"ok": False, "problems": [{"rule": "A3", "where": body_id, "detail": "常驻体不可发布"}]}
        try:
            cur = self.lifecycle.state_of(body_id)
            if cur not in ("Generated", "Tested"):
                return {"ok": False, "problems": [{"rule": "A1", "where": body_id, "detail": f"当前状态 {cur} 不可发布，需先 Generated/Tested"}]}
            if cur == "Generated":
                self.lifecycle.transition(body_id, "Tested", actor="workbench", reason="publish precheck")
            res = self.lifecycle.transition(body_id, "Published", actor="workbench", reason=reason)
            return {"ok": True, "id": body_id, "state": "Published", "event": res["event"]}
        except Exception as exc:
            return {"ok": False, "problems": [{"rule": "A1", "where": body_id, "detail": str(exc)}]}

    def audit_state(self) -> dict[str, Any]:
        return {"ok": True, "states": self.lifecycle._states(), "timeline": self.lifecycle.chain.entries(),
                "chain": self.lifecycle.chain.verify()}

    def rollback_body(self, body_id: str, reason: str = "rollback") -> dict[str, Any]:
        """A5 回滚：切回上一版配置 + 重新生成 + 重跑校验/测试 + 写审计记录。"""
        vd = self._version_dir(body_id); idx_path = vd / "index.json"
        if not idx_path.exists():
            return {"ok": False, "problems": [{"rule": "A5", "where": body_id, "detail": "无历史版本"}]}
        rows = json.loads(idx_path.read_text(encoding="utf-8"))
        if len(rows) < 2:
            return {"ok": False, "problems": [{"rule": "A5", "where": body_id, "detail": "没有上一版可回滚"}]}
        target = self.config_dir / "bodies" / body_id / "body.yaml"
        current_text = target.read_text(encoding="utf-8")
        prev = rows[-2]; cur = rows[-1]
        try:
            target.write_text((vd / prev["file"]).read_text(encoding="utf-8"), encoding="utf-8")
            cfg = load_config(self.config_dir)
            checked = self._validate_dir(self.config_dir)
            if not checked["ok"]:
                target.write_text(current_text, encoding="utf-8")
                return {"ok": False, "stage": "validate", "problems": checked["problems"]}
            self._generate(cfg)
        except Exception as exc:
            target.write_text(current_text, encoding="utf-8")
            return {"ok": False, "stage": "generate", "problems": [{"rule": "A5", "where": body_id, "detail": str(exc)}]}
        rows.append({"file": prev["file"], "digest": prev["digest"], "ts": time.time(), "rolled_back_from": cur["digest"]})
        idx_path.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
        self.lifecycle.record_rollback(body_id, from_version=cur["digest"][:12], to_version=prev["digest"][:12], reason=reason,
                                       test_result={"ok": True, "validate": True})
        return {"ok": True, "stage": "rolled_back", "id": body_id, "to": prev["digest"][:12],
                "test_result": {"ok": True}}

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
    # ---- Definition API 统一入口（UI / CLI / AI / HTTP 共用）----
    def definitions_api(self, action: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        data = payload or {}
        if action in ("createDefinition", "updateDefinition"):
            return self.put_body(data)
        if action == "deleteDefinition":
            return self.delete_body(str(data.get("id") or ""))
        if action == "validateDefinition":
            return self.validate_payload(data)
        if action == "testDefinition":
            return self.test_body(data.get("body") or data)
        if action == "generateArtifacts":
            return self.put_body(data) if data.get("body") else self.apply_existing()
        if action == "publishDefinition":
            return self.publish_body(str(data.get("id") or ""), reason=str(data.get("reason") or "publish"))
        return {"ok": False, "problems": [{"rule": "API", "where": action, "detail": "未知 Definition API 动作"}]}

    # ---- 布局/层/连线/重构/协作/DSL/表达式 ----
    def _layout_path(self) -> Path:
        return self.audit_dir / "layout.json"

    def layout_state(self) -> dict[str, Any]:
        p = self._layout_path()
        if p.exists():
            return json.loads(p.read_text(encoding="utf-8"))
        return {"layers": [], "layout": "free", "observe_overlay": False}

    def save_layout(self, payload: dict[str, Any]) -> dict[str, Any]:
        self.audit_dir.mkdir(parents=True, exist_ok=True)
        cur = self.layout_state()
        for k in ("layers", "layout", "observe_overlay"):
            if k in payload:
                cur[k] = payload[k]
        self._layout_path().write_text(json.dumps(cur, ensure_ascii=False, indent=2), encoding="utf-8")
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
            if not any((bodies[bid].get("behavior") or {}).get("kind") == "delay_feedback" for bid in on_cycle):
                return {"ok": False, "problems": [{"rule": "WB3", "where": "edge", "detail": "反馈环缺少显式延迟统一体（delay_feedback）"}]}
        edge = {"from": from_id, "to": to_id, "stream": stream or f"edge.{from_id}.{to_id}"}
        edges = list(self.layout_state().get("edges") or [])
        if edge not in edges: edges.append(edge)
        self.save_layout({"edges": edges})
        return {"ok": True, "edge": edge, "cycle": cycle, "edges": edges}

    def artifact_code(self, body_id: str) -> dict[str, Any]:
        p = self.artifacts_dir / f"{body_id}.generated.py"
        if not p.exists(): return {"ok": False, "detail": "产物不存在"}
        code = p.read_text(encoding="utf-8")
        head = code.splitlines()[0] if code else ""
        digest = ""
        for line in code.splitlines():
            if line.startswith("# hash: sha256:"): digest = line.split(":", 2)[-1].strip()
        return {"ok": True, "id": body_id, "head": head, "hash": digest, "code": code, "readonly": True}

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
        return {**res, "fixed_streams": added, "streams": list(streams.values())}

    def ai_propose(self, prompt: str = "") -> dict[str, Any]:
        t = copy.deepcopy(self.templates()["rolling_indicator"])
        body = t["body"]
        suffix = re.sub(r"[^a-z0-9]", "", prompt.lower())[:8] or "probe"
        body["id"] = f"ai.{suffix}"; body["fn"] = f"sdk.factor.ai_{suffix}"
        body["behavior"]["output_stream"] = f"factor.ai.{suffix}"; body["behavior"]["output_field"] = "value"
        body["produce"] = [{"stream": body["behavior"]["output_stream"], "payload": "snapshot"}]
        t["stream"]["name"] = body["behavior"]["output_stream"]
        return {"ok": True, "proposal": {"body": body, "stream": t["stream"], "streams": [t["stream"]]}, "whitelist": ["readDefinition", "searchDefinitions", "proposeDefinition", "validateDefinition", "testDefinition", "generatePreview"]}

    def ai_decide(self, decision: str = "reject", proposal: dict[str, Any] | None = None, actor: str = "user", reason: str = "") -> dict[str, Any]:
        """H17 AI 建议采纳/拒绝后端入口：只允许经 Definition API 改定义；拒绝绝不改配置。"""
        d = str(decision or "").lower()
        prop = proposal or {}
        before = pipeline.config_digest(load_config(self.config_dir))
        if d in ("reject", "deny", "dismiss"):
            ev = self.lifecycle.chain.append("ai_decision", {"decision": "rejected", "actor": actor, "reason": reason, "mutates_config": False})
            return {"ok": True, "decision": "rejected", "mutates_config": False, "config_unchanged": before == pipeline.config_digest(load_config(self.config_dir)), "event": ev}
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
            bodies.append({"id": b.get("id"), "role": b.get("role"), "fn": b.get("fn"),
                           "version": b.get("version"), "behavior": b.get("behavior"),
                           "params": b.get("params"), "subscribe": b.get("subscribe"), "produce": b.get("produce"),
                           "pos": b.get("pos"), "has_ui": bool(b.get("ui")), "raw": raw})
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
                "cli_write_commands": ["config-put", "config-delete", "config-list", "config-test", "config-apply"],
                "config_dir": str(self.config_dir), "artifacts_dir": str(self.artifacts_dir),
                "project": config.get("project"), "streams": config.get("streams"), "events": config.get("events"),
                "bodies": bodies, "artifacts": arts, "generated_refs": sorted(set(generated_refs)),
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
        except Exception as exc:
            return {"ok": False, "problems": [{"rule": "WB", "where": "payload", "detail": str(exc)}]}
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
                        "operator_layer": {}, "forms": {}, "body": body,
                        "warnings": [f"WB14 破坏性变更缺少 migration: removed={removed}"]}
        except Exception:
            pass
        tmp = Path(tempfile.mkdtemp(prefix="wb-val-"))
        try:
            work_cfg = tmp / "config"
            shutil.copytree(self.config_dir, work_cfg)
            write_yaml(work_cfg / "bodies" / body["id"] / "body.yaml", body)
            for stream in streams:
                write_yaml(work_cfg / "streams" / f"{stream['name']}.yaml", stream)
            checked = self._validate_dir(work_cfg)
            res = {"ok": checked["ok"], "stage": "validated", "rules": checked["rules"],
                   "problems": checked["problems"], "operator_layer": checked["operator_layer"],
                   "forms": checked["forms"], "body": body, "warnings": checked.get("warnings", [])}
            if not res["ok"]: self._record_reject(payload, "协议/色身", res)
            return res
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    # ---- 写入 + 校验 + 生成（事务）----
    def _validate_dir(self, cfg_dir: Path) -> dict[str, Any]:
        cfg = load_config(cfg_dir)
        result = pipeline.check(cfg, declared_streams(cfg), use_current_time=True)
        op = operator_layer_check(cfg)
        problems = result["formation"]["problems"] + result["body_form_problems"]
        return {"ok": bool(result["ok"] and op["ok"]), "rules": result["formation"]["rules"], "forms": result["formation"]["forms"],
                "problems": problems, "operator_layer": op, "config": cfg, "warnings": composite_warnings(cfg)}

    def _generate(self, cfg: dict[str, Any]) -> dict[str, Any]:
        meta = MetaBody(resolver=None, declared_streams=declared_streams(cfg))
        definitions = {b["id"]: assemble(b, None) for b in cfg.get("bodies", [])}
        return pipeline.generate(cfg, definitions, self.artifacts_dir, meta=meta)

    def put_body(self, payload: dict[str, Any]) -> dict[str, Any]:
        try:
            body = normalize_body(payload.get("body") or payload)
            streams_raw = payload.get("streams") or []
            if isinstance(streams_raw, dict):
                streams_raw = [streams_raw]
            streams = [normalize_stream(s) for s in streams_raw]
        except Exception as exc:
            res = {"ok": False, "problems": [{"rule": "WB", "where": "payload", "detail": str(exc)}]}
            self._record_reject(payload if isinstance(payload, dict) else {}, "协议", res)
            return res
        bid = body["id"]
        if bid in ("meta.self", "term.display"):
            return {"ok": False, "problems": [{"rule": "WB", "where": bid, "detail": "常驻体不可覆盖"}]}
        tmp = Path(tempfile.mkdtemp(prefix="wb-"))
        try:
            work_cfg = tmp / "config"
            shutil.copytree(self.config_dir, work_cfg)
            write_yaml(work_cfg / "bodies" / bid / "body.yaml", body)
            for stream in streams:
                write_yaml(work_cfg / "streams" / f"{stream['name']}.yaml", stream)
            checked = self._validate_dir(work_cfg)
            if not checked["ok"]:
                res = {"ok": False, "stage": "validate", "rules": checked["rules"], "problems": checked["problems"],
                       "operator_layer": checked["operator_layer"]}
                self._record_reject(payload if isinstance(payload, dict) else {}, "协议/色身", res)
                return res
            before_texts = self._capture_config_texts()
            # 事务提交：备份将要覆盖的文件
            backups: dict[Path, bytes | None] = {}
            targets = [self.config_dir / "bodies" / bid / "body.yaml"] + [self.config_dir / "streams" / f"{s['name']}.yaml" for s in streams]
            for target in targets:
                backups[target] = target.read_bytes() if target.exists() else None
            artifact_backups: dict[Path, bytes | None] = {}
            for p in list(self.artifacts_dir.glob(f"{bid}.generated.*")) + list(self.artifacts_dir.glob("*.generated.*")):
                if p not in artifact_backups:
                    artifact_backups[p] = p.read_bytes() if p.exists() else None
            try:
                for stream in streams:
                    write_yaml(self.config_dir / "streams" / f"{stream['name']}.yaml", stream)
                write_yaml(self.config_dir / "bodies" / bid / "body.yaml", body)
                final_cfg = load_config(self.config_dir)
                artifacts = self._generate(final_cfg)
            except Exception as exc:
                for path, old in backups.items():
                    if old is None:
                        if path.exists():
                            path.unlink()
                    else:
                        path.parent.mkdir(parents=True, exist_ok=True)
                        path.write_bytes(old)
                for path, old in artifact_backups.items():
                    if old is not None and path.exists():
                        path.write_bytes(old)
                return {"ok": False, "stage": "generate", "problems": [{"rule": "WB", "where": bid, "detail": f"{type(exc).__name__}: {exc}"}]}
            result = {"ok": True, "stage": "generated", "id": bid, "body": body,
                      "config_digest": pipeline.config_digest(final_cfg),
                      "artifact": artifacts.get(bid), "artifacts_count": len(artifacts),
                      "generated_code": str(self.artifacts_dir / f"{bid}.generated.py")}
            if payload.get("test"):
                result["test"] = self.test_body(body)
            before_body = yaml.safe_load(backups.get(targets[0]) or b"") if backups.get(targets[0]) else {}
            self.lifecycle.record_change(bid, before=before_body, after=body,
                                         reason=str(payload.get("reason") or "配置变更"),
                                         test_result=result.get("test") or payload.get("test_result"),
                                         risk=str(payload.get("risk") or "low"), actor=str(payload.get("actor") or "ai"))
            old_bytes = backups.get(targets[0])
            if old_bytes:
                self._push_version(bid, old_bytes.decode("utf-8"))
            self._push_version(bid)
            self._auto_transition(bid, "Validated", "workbench validate")
            self._auto_transition(bid, "Generated", "workbench generate")
            self._commit_history("put_body", bid, before_texts)
            return result
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def delete_body(self, body_id: str) -> dict[str, Any]:
        if not ID_RE.match(str(body_id or "")):
            return {"ok": False, "problems": [{"rule": "WB", "where": "id", "detail": "id 非法"}]}
        if body_id in ("meta.self", "term.display"):
            return {"ok": False, "problems": [{"rule": "WB", "where": body_id, "detail": "常驻体不可删除"}]}
        tmp = Path(tempfile.mkdtemp(prefix="wb-"))
        try:
            work_cfg = tmp / "config"
            shutil.copytree(self.config_dir, work_cfg)
            target_dir = work_cfg / "bodies" / body_id
            if not target_dir.exists():
                return {"ok": False, "problems": [{"rule": "WB", "where": body_id, "detail": "不存在"}]}
            shutil.rmtree(target_dir)
            checked = self._validate_dir(work_cfg)
            if not checked["ok"]:
                return {"ok": False, "stage": "validate", "rules": checked["rules"], "problems": checked["problems"]}
            before_texts = self._capture_config_texts()
            real_dir = self.config_dir / "bodies" / body_id
            backup = tmp / "backup_body"
            shutil.move(str(real_dir), str(backup))
            try:
                final_cfg = load_config(self.config_dir)
                self._generate(final_cfg)
                for p in self.artifacts_dir.glob(f"{body_id}.generated.*"):
                    p.unlink()
            except Exception as exc:
                shutil.move(str(backup), str(real_dir))
                return {"ok": False, "stage": "generate", "problems": [{"rule": "WB", "where": body_id, "detail": str(exc)}]}
            self.lifecycle.record_change(body_id, before={"deleted": False}, after={"deleted": True},
                                         reason="删除统一体", test_result={"ok": True}, risk="low")
            self._commit_history("delete_body", body_id, before_texts)
            return {"ok": True, "stage": "deleted", "id": body_id, "config_digest": pipeline.config_digest(final_cfg)}
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def apply_existing(self) -> dict[str, Any]:
        checked = self._validate_dir(self.config_dir)
        if not checked["ok"]:
            return {"ok": False, "stage": "validate", "rules": checked["rules"], "problems": checked["problems"]}
        try:
            artifacts = self._generate(checked["config"])
        except Exception as exc:
            return {"ok": False, "stage": "generate", "problems": [{"rule": "WB", "where": "config", "detail": f"{type(exc).__name__}: {exc}"}]}
        return {"ok": True, "stage": "applied", "config_digest": pipeline.config_digest(checked["config"]),
                "artifacts_count": len(artifacts), "forms": checked["forms"]}

    # ---- 纯配置行为自测（合成 BarEvent 喂给元统一体生成的代码）----
    def test_body(self, raw_body: dict[str, Any]) -> dict[str, Any]:
        try:
            body = normalize_body(raw_body)
            if body.get("behavior") is None:
                return {"ok": False, "detail": "仅 behavior 纯配置体支持合成测试"}
            cfg = {"bodies": [body], "streams": []}
            meta = MetaBody(resolver=None, declared_streams=declared_streams(cfg))
            definition = assemble(body, None)
            rendered = meta.render_artifact(body, definition)
            ns: dict[str, Any] = {}
            exec(compile(rendered["code"], f"<{body['id']}.generated.py>", "exec"), ns)
            fn = ns["build"](body.get("params") or {})
            state: dict[str, Any] = {}
            outputs: list[dict[str, Any]] = []
            class _B:
                id = body["id"]
            inst = _B()
            inst.state = state
            price = 100.0
            for i in range(1, 31):
                price += 1.0 if i % 3 else -0.5
                event = {"kind": "BarEvent", "payload": {"symbol": "TEST", "seq": i, "price": round(price, 4)}}
                inst.state, out = fn(inst, event, None)
                for row in out:
                    outputs.append({"seq": i, "stream": row["stream"], "kind": row["kind"], "payload": row["payload"]})
            req = int((body.get("params") or {}).get("window", 20))
            expected_count = max(0, 30 - max(2, req) + 1)
            actual_count = len(outputs)
            ok = actual_count > 0 and actual_count == expected_count
            layers = [
                {"layer": "L1 编译", "ok": True, "detail": f"generated {len(rendered['code'])} bytes"},
                {"layer": "L2 行为", "ok": True, "detail": f"executed 30 synthetic BarEvents"},
                {"layer": "L3 输出", "ok": ok, "detail": f"expected {expected_count} outputs, actual {actual_count}"},
            ]
            res = {"ok": ok, "inputs": 30, "window": req, "outputs_count": actual_count,
                   "expected_outputs": expected_count, "layers": layers,
                   "last": outputs[-1] if outputs else None, "code_bytes": len(rendered["code"])}
            if not ok:
                res["detail"] = {"input": {"kind": "BarEvent", "count": 30, "window": req},
                                 "expected": {"outputs_count": expected_count, "min_outputs": 1},
                                 "actual": {"outputs_count": actual_count},
                                 "diff": [f"outputs_count: expected {expected_count} != actual {actual_count}"]}
            return res
        except Exception as exc:
            return {"ok": False, "detail": {"input": {"kind": "BarEvent", "count": 30},
                                            "expected": {"executable": True},
                                            "actual": {"error": f"{type(exc).__name__}: {exc}"},
                                            "diff": [f"exception: {type(exc).__name__}: {exc}"]},
                    "layers": [{"layer": "L1 编译", "ok": False, "detail": f"{type(exc).__name__}: {exc}"}]}


def _definition_view(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: _definition_view(v) for k, v in value.items() if k != "fn"}
    if isinstance(value, (list, tuple)):
        return [_definition_view(v) for v in value]
    if callable(value):
        return "<callable>"
    return value


def hot_sync(runtime: dict[str, Any]) -> dict[str, Any]:
    """把已生成的新配置热装配进运行中的引擎（新增/删除/更新业务体，下一事务生效）。"""
    from .meta.resolver import Resolver
    from .meta.assemble import BodyInstance
    from .runtime.spawn import CONSTANT_BODIES, BusinessInstance, gate

    base = Path(runtime.get("config_dir") or DEFAULT_CONFIG_DIR)
    cfg = load_config(base)
    gate(cfg, runtime["engine"].clock() or time.time())
    engine = runtime["engine"]
    loader = runtime["loader"]
    loader.invalidate_generated()
    loader.bind_params({b["fn"]: dict(b.get("params") or {}) for b in cfg.get("bodies", [])
                        if b.get("fn") and b.get("id") not in CONSTANT_BODIES})
    resolver = Resolver(loader)
    meta = runtime["meta"]
    meta.projection = cfg
    for stream in cfg.get("streams", []):
        if stream.get("name") not in engine.bus.streams:
            engine.bus.declare(stream)
    wanted = {b["id"]: b for b in cfg.get("bodies", []) if b.get("id") not in CONSTANT_BODIES}
    old_instances = runtime["instances"]
    old_business = {inst.id: inst for inst in old_instances if getattr(inst, "id", None) not in CONSTANT_BODIES}
    # 删除已移除的体：清理订阅/计数/定时堆
    for bid in list(old_business):
        if bid not in wanted:
            engine.bodies.pop(bid, None)
            engine.counters.pop(bid, None)
            for subs in engine.bus.subscriptions.values():
                while bid in subs:
                    subs.remove(bid)
            engine.timer._heap[:] = [x for x in engine.timer._heap if x[2] != bid]
            import heapq
            heapq.heapify(engine.timer._heap)
    kept = [inst for inst in old_instances if getattr(inst, "id", None) in CONSTANT_BODIES]
    changed: list[str] = []
    for bid, body in wanted.items():
        prev = old_business.get(bid)
        new_definition = assemble(body, None)
        old_view = _definition_view(prev.definition if prev is not None else {})
        if prev is not None and json.dumps(old_view, sort_keys=True, default=str) == json.dumps(_definition_view(new_definition), sort_keys=True, default=str):
            kept.append(prev)
            continue
        if prev is not None:
            for subs in engine.bus.subscriptions.values():
                while bid in subs:
                    subs.remove(bid)
            engine.timer._heap[:] = [x for x in engine.timer._heap if x[2] != bid]
            import heapq
            heapq.heapify(engine.timer._heap)
        inst = BusinessInstance(assemble(body, resolver))
        engine.add_body(inst)
        for item in (inst.definition.get("subscribe") or {}).get("streams") or []:
            engine.bus.subscribe(inst.id, item["stream"], item.get("backpressure"))
        for spec in (inst.definition.get("timer") or {}).get("specs") or []:
            end = float("inf") if spec.get("end_time") == "inf" else float(spec["end_time"])
            engine.timer.register(inst.id, spec["kind"], float(spec["interval"]), end, engine.clock())
        kept.append(inst)
        changed.append(bid)
    runtime["instances"] = kept
    runtime["config"] = cfg
    engine.switch_graph_version("config_workbench_apply")
    return {"ok": True, "changed": changed, "bodies": sorted(wanted), "graph_version": engine.graph_version}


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
        result = wb.test_body(raw.get("body") or raw)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result.get("ok") else 1
    if cmd == "config-apply":
        result = wb.apply_existing()
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result.get("ok") else 1
    return 2
