"""资源线 · Workbench 事件算子。

TXT-36/57：设计器与注册表是配置生成的统一体，其 fn 只依赖本资源线算子；
本模块承载 DesignerCommand 动作路由与 RegistryCommand 查询业务，
宿主 Workbench 仅作为公开 Definition API 适配器传入，不再承载事件动作实现。
"""
from __future__ import annotations

import json
from typing import Any


def designer_event_action(host: Any, action: str, payload: dict[str, Any]) -> dict[str, Any]:
    """DesignerCommand → 定义 API 动作路由（纯数据转换后调用宿主公开方法）。"""
    try:
        payload = json.loads(json.dumps(payload, ensure_ascii=False))
    except Exception:
        payload = {}
    if action in ("state", "render"):
        return host._designer_state_raw()
    if action == "review":
        return host.review_action(str(payload.get("id") or payload.get("body_id") or ""), str(payload.get("action") or ""),
                                  actor=str(payload.get("actor") or "reviewer"), reason=str(payload.get("reason") or ""),
                                  assignee=str(payload.get("assignee") or ""))
    if action == "review_state":
        return host.review_state(str(payload.get("id") or payload.get("body_id") or ""))
    if action == "put":
        return host.put_body(payload)
    if action == "publish":
        return host.publish_body(str(payload.get("body_id") or ""), reason=str(payload.get("reason") or "publish"),
                                 approvals=payload.get("approvals"), release_type=str(payload.get("release_type") or "candidate"),
                                 release_notes=payload.get("release_notes"))
    if action == "rollback":
        return host.rollback_body(str(payload.get("body_id") or ""), reason=str(payload.get("reason") or "rollback"), approvals=payload.get("approvals"))
    # TXT-36/57：其余 HTTP 写路由同样作为 DesignerCommand 进入主引擎事件流，不再旁路直调
    if action == "validate":
        return host.validate_payload(payload)
    if action == "delete":
        return host.delete_body(str(payload.get("id") or ""))
    if action == "test":
        return host.test_body(payload.get("body") or payload, streams=payload.get("streams"))
    if action == "apply":
        return host.apply_existing()
    if action == "definitions":
        act = str(payload.get("action") or "")
        pl = dict(payload.get("payload") or {})
        if act == "publishDefinition":
            return host.publish_body(str(pl.get("id") or ""), reason=str(pl.get("reason") or "publish"),
                                     approvals=pl.get("approvals"), release_type=str(pl.get("release_type") or "candidate"))
        return host.definitions_api(act, pl)
    if action == "connect":
        return host.connect(str(payload.get("from") or ""), str(payload.get("to") or ""), payload.get("stream"))
    if action == "layout":
        if payload.get("action") == "add_layer":
            return host.add_layer(str(payload.get("name") or ""), "add")
        if payload.get("action") == "delete_layer":
            return host.add_layer(str(payload.get("name") or ""), "delete")
        return host.save_layout(payload)
    if action == "refactor":
        return host.refactor(str(payload.get("id") or ""), str(payload.get("op") or ""), str(payload.get("reason") or ""))
    if action == "collab":
        return host.collab(str(payload.get("action") or "list"), payload.get("payload") or {})
    if action == "artifact":
        return host.artifact_code(str(payload.get("id") or ""))
    if action == "dsl":
        return host.dsl(str(payload.get("action") or "export"), payload.get("payload") or {})
    if action == "expr":
        return host.expr_eval(str(payload.get("expression") or ""))
    if action == "autofix":
        return host.autofix(payload)
    if action == "ai_propose":
        return host.ai_propose(str(payload.get("prompt") or ""))
    if action == "ai_decide":
        return host.ai_decide(str(payload.get("decision") or "reject"), payload.get("proposal"),
                              actor=str(payload.get("actor") or "user"), reason=str(payload.get("reason") or ""))
    if action == "undo":
        return host.undo(actor=str(payload.get("actor") or "user"))
    if action == "redo":
        return host.redo(actor=str(payload.get("actor") or "user"))
    return {"ok": False, "detail": f"未知设计器事件动作: {action}"}


def registry_event_query(host: Any, query: str) -> dict[str, Any]:
    """RegistryCommand → 配置/生命周期/审计摘要查询（经宿主公开只读定义 API）。"""
    rows = host.registry_rows()
    return {"ok": True, "query": query, "total": len(rows), "bodies": rows,
            "audit_ok": host.lifecycle.chain.verify()["ok"], "config_digest": host.config_digest_value()}