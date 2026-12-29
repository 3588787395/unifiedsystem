"""Definition API 固定方法（P5/G6 四入口同源）：UI/CLI/AI/API 只能走同一事务与生命周期。"""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
from typing import Any

from .lifecycle import LifecycleError, LifecycleStore, STATES

ALLOWED_PATCH_KEYS = {
    "params", "ui", "modules", "subscribe", "produce", "timer", "state", "children",
    "pos", "role", "version", "fn", "test_suite",
}
AI_FORBIDDEN_KEYS = {"core", "engine", "artifact", "generated", "code", "exec", "eval"}


def _digest(value: Any) -> str:
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


class DefinitionAPI:
    """包装 WorkbenchSession 的同一候选事务；所有方法校验、生成、发布均不绕路。"""

    METHODS = ("createDefinition", "updateDefinition", "deleteDefinition", "validateDefinition",
               "testDefinition", "generateArtifacts", "publishDefinition", "archiveDefinition",
               "getLifecycle", "runPipeline")

    def __init__(self, session: Any, *, source: str = "api", actor: str = "user",
                 lifecycle_path: str | Path | None = None) -> None:
        if source == "ai":
            source = "agent"
        if source not in ("api", "cli", "ui", "scheduler", "agent"):
            raise ValueError(f"非法入口来源: {source}")
        self.session = session
        self.source = source
        self.actor = actor
        cfg = Path(session.config_dir)
        self.lifecycle_path = Path(lifecycle_path) if lifecycle_path else (cfg.parent / f".{cfg.name}.lifecycle.json")

    # ---------------- lifecycle ----------------
    def _store(self) -> LifecycleStore:
        return LifecycleStore(self.lifecycle_path, clock=lambda: float(getattr(self.session, "change_seq", 0)))

    def _current_body(self, body_id: str) -> dict[str, Any] | None:
        cfg = self.session._safe_cfg()
        body = next((b for b in cfg.get("bodies") or [] if isinstance(b, dict) and b.get("id") == body_id), None)
        return copy.deepcopy(body) if body else None

    def _ensure_draft(self, body_id: str) -> dict[str, Any]:
        store = self._store()
        if store.state(body_id) is None:
            body = self._current_body(body_id)
            if body is None:
                raise LifecycleError("GOV-LIFE-01", f"统一体不存在，无法登记 Draft: {body_id}")
            store.draft(body_id, body, actor=self.actor, source=self.source)
        return store.get(body_id) or {}

    def _transition_if(self, body_id: str, target: str, evidence: dict[str, Any]) -> dict[str, Any]:
        store = self._store()
        cur = store.state(body_id)
        if cur not in STATES:
            raise LifecycleError("GOV-LIFE-01", f"生命周期不存在: {body_id}")
        idx_cur, idx_tgt = STATES.index(cur), STATES.index(target)
        if idx_tgt <= idx_cur:
            return store.get(body_id) or {}
        # 不允许跳级：必须恰好下一态
        store.transition(body_id, target, evidence, actor=self.actor, source=self.source)
        return store.get(body_id) or {}

    def _lifecycle_view(self, body_id: str) -> dict[str, Any]:
        store = self._store()
        return {"state": store.state(body_id), "history": store.history(body_id)}

    def _check_ai_payload(self, payload: Any) -> str | None:
        if self.source != "agent":
            return None
        text = json.dumps(payload, ensure_ascii=False, sort_keys=True)
        for bad in AI_FORBIDDEN_KEYS:
            if f'"{bad}"' in text:
                return f"AI 白名单拒绝：禁止触及 {bad}"
        return None

    # ---------------- fixed API methods ----------------
    def createDefinition(self, body: dict[str, Any]) -> dict[str, Any]:
        ai_err = self._check_ai_payload(body)
        if ai_err:
            return {"ok": False, "issues": [ai_err], "lifecycle": None}
        bid = str(body.get("id") or "") if isinstance(body, dict) else ""
        if not bid:
            return {"ok": False, "issues": ["createDefinition 需要 body.id"], "lifecycle": None}
        if self._current_body(bid) is not None:
            return {"ok": False, "issues": [f"定义已存在: {bid}"], "lifecycle": self._lifecycle_view(bid)}
        if set(body) - ALLOWED_PATCH_KEYS - {"id", "ui", "params", "modules"}:
            extra = sorted(set(body) - ALLOWED_PATCH_KEYS - {"id"})
            return {"ok": False, "issues": [f"BodySpec 含非法字段: {extra}"], "lifecycle": None}
        res = self.session.upsert_body(copy.deepcopy(body))
        if res.get("ok"):
            self._store().draft(bid, body, actor=self.actor, source=self.source)
        return {**res, "lifecycle": self._lifecycle_view(bid)}

    def updateDefinition(self, body_id: str, patch: dict[str, Any]) -> dict[str, Any]:
        ai_err = self._check_ai_payload(patch)
        if ai_err:
            return {"ok": False, "issues": [ai_err], "lifecycle": self._lifecycle_view(body_id)}
        if not isinstance(patch, dict) or set(patch) - ALLOWED_PATCH_KEYS:
            extra = sorted(set(patch) - ALLOWED_PATCH_KEYS) if isinstance(patch, dict) else []
            return {"ok": False, "issues": [f"patch 字段不在白名单: {extra}"], "lifecycle": self._lifecycle_view(body_id)}
        self._ensure_draft(body_id)
        res = self.session.update_body(body_id, patch)
        return {**res, "lifecycle": self._lifecycle_view(body_id)}

    def deleteDefinition(self, body_id: str) -> dict[str, Any]:
        res = self.session.delete_body(body_id)
        return {**res, "lifecycle": self._lifecycle_view(body_id)}

    def validateDefinition(self, body_id: str | None = None) -> dict[str, Any]:
        if not body_id:
            st = self.session.state()
            return {"ok": bool(st.get("validation", {}).get("ok")), "issues": st.get("validation", {}).get("issues") or [],
                    "plan_hash": st.get("validation", {}).get("plan_hash")}
        ai_err = self._check_ai_payload({"id": body_id})
        if ai_err:
            return {"ok": False, "issues": [ai_err], "lifecycle": self._lifecycle_view(body_id)}
        self._ensure_draft(body_id)
        st = self.session.state()
        val = st.get("validation") or {}
        if not val.get("ok"):
            return {"ok": False, "issues": val.get("issues") or ["校验失败"], "plan_hash": None,
                    "lifecycle": self._lifecycle_view(body_id)}
        try:
            lc = self._transition_if(body_id, "Validated",
                                     {"valid": True, "schema_version": "1.0.0", "plan_hash": val.get("plan_hash")})
        except LifecycleError as exc:
            return {"ok": False, "issues": [str(exc)], "lifecycle": self._lifecycle_view(body_id)}
        return {"ok": True, "issues": [], "plan_hash": val.get("plan_hash"), "lifecycle": lc}

    def generateArtifacts(self, body_id: str | None = None) -> dict[str, Any]:
        if body_id:
            ai_err = self._check_ai_payload({"id": body_id})
            if ai_err:
                return {"ok": False, "issues": [ai_err], "lifecycle": self._lifecycle_view(body_id)}
            cur = self._store().state(body_id)
            if cur not in ("Validated", "Generated", "Tested", "Published"):
                return {"ok": False, "issues": [f"生命周期必须先 Validated 才能 Generated（当前 {cur}）"],
                        "lifecycle": self._lifecycle_view(body_id)}
        res = self.session.generate_preview()
        if not res.get("ok"):
            return {**res, "lifecycle": self._lifecycle_view(body_id) if body_id else None}
        lc = None
        if body_id:
            try:
                lc = self._transition_if(body_id, "Generated", {"artifact_hash": res["artifact_hash"], "plan_hash": res.get("plan_hash")})
            except LifecycleError as exc:
                return {"ok": False, "issues": [str(exc)], "lifecycle": self._lifecycle_view(body_id)}
        return {"ok": True, "issues": [], "plan_hash": res.get("plan_hash"), "artifact_hash": res.get("artifact_hash"),
                "path": res.get("path"), "files": res.get("files"), "diff": res.get("diff"),
                "lifecycle": lc, "state": res.get("state")}

    def testDefinition(self, body_id: str | None = None) -> dict[str, Any]:
        if body_id:
            ai_err = self._check_ai_payload({"id": body_id})
            if ai_err:
                return {"ok": False, "issues": [ai_err], "lifecycle": self._lifecycle_view(body_id)}
            cur = self._store().state(body_id)
            if cur not in ("Generated", "Tested", "Published"):
                return {"ok": False, "issues": [f"生命周期必须先 Generated 才能 Tested（当前 {cur}）"],
                        "lifecycle": self._lifecycle_view(body_id)}
        res = self.session.test_layers()
        lc = None
        if body_id and res.get("ok"):
            try:
                lc = self._transition_if(body_id, "Tested", {"tests_passed": True, "test_report_digest": _digest({"layers": res.get("layers"), "problems": res.get("problems")})})
            except LifecycleError as exc:
                return {"ok": False, "issues": [str(exc)], "lifecycle": self._lifecycle_view(body_id)}
        return {"ok": bool(res.get("ok")), "issues": res.get("problems") or [], "layers": res.get("layers"),
                "lifecycle": lc, "state": res.get("state")}

    def publishDefinition(self, body_id: str | None = None) -> dict[str, Any]:
        if body_id:
            ai_err = self._check_ai_payload({"id": body_id})
            if ai_err:
                return {"ok": False, "issues": [ai_err], "lifecycle": self._lifecycle_view(body_id)}
            cur = self._store().state(body_id)
            if cur not in ("Tested", "Published"):
                return {"ok": False, "issues": [f"生命周期必须先 Tested 才能 Published（当前 {cur}）"],
                        "lifecycle": self._lifecycle_view(body_id)}
        res = self.session.publish()
        lc = None
        if body_id and res.get("ok"):
            try:
                token = getattr(self.session, "last_token", None) or "unknown"
                lc = self._transition_if(body_id, "Published", {"rollback_token": token})
            except LifecycleError as exc:
                return {"ok": False, "issues": [str(exc)], "lifecycle": self._lifecycle_view(body_id)}
        return {"ok": bool(res.get("ok")), "issues": res.get("issues") or [], "token": getattr(self.session, "last_token", None),
                "lifecycle": lc, "state": res.get("state")}

    def archiveDefinition(self, body_id: str, reason: str = "archived") -> dict[str, Any]:
        ai_err = self._check_ai_payload({"id": body_id})
        if ai_err:
            return {"ok": False, "issues": [ai_err], "lifecycle": self._lifecycle_view(body_id)}
        try:
            rec = self._transition_if(body_id, "Archived", {"reason": reason})
        except LifecycleError as exc:
            return {"ok": False, "issues": [str(exc)], "lifecycle": self._lifecycle_view(body_id)}
        return {"ok": True, "issues": [], "lifecycle": rec}

    def getLifecycle(self, body_id: str) -> dict[str, Any]:
        return {"ok": True, "body_id": body_id, "lifecycle": self._lifecycle_view(body_id)}

    def runPipeline(self, body_id: str, patch: dict[str, Any] | None = None, *, publish: bool = True) -> dict[str, Any]:
        """完整同源管线：update → validate → generate → test → publish（不跳级，每步写审计）。"""
        steps: list[dict[str, Any]] = []
        try:
            if patch:
                r = self.updateDefinition(body_id, patch)
                steps.append({"method": "updateDefinition", "ok": bool(r.get("ok"))})
                if not r.get("ok"):
                    return {"ok": False, "steps": steps, "issues": r.get("issues") or [], "lifecycle": self._lifecycle_view(body_id)}
            r = self.validateDefinition(body_id); steps.append({"method": "validateDefinition", "ok": bool(r.get("ok")), "plan_hash": r.get("plan_hash")})
            if not r.get("ok"):
                return {"ok": False, "steps": steps, "issues": r.get("issues") or [], "lifecycle": self._lifecycle_view(body_id)}
            plan_hash = r.get("plan_hash")
            g = self.generateArtifacts(body_id); steps.append({"method": "generateArtifacts", "ok": bool(g.get("ok")), "artifact_hash": g.get("artifact_hash")})
            if not g.get("ok"):
                return {"ok": False, "steps": steps, "issues": g.get("issues") or [], "lifecycle": self._lifecycle_view(body_id)}
            t = self.testDefinition(body_id); steps.append({"method": "testDefinition", "ok": bool(t.get("ok"))})
            if not t.get("ok"):
                return {"ok": False, "steps": steps, "issues": t.get("issues") or [], "lifecycle": self._lifecycle_view(body_id)}
            p = None
            if publish:
                p = self.publishDefinition(body_id); steps.append({"method": "publishDefinition", "ok": bool(p.get("ok")), "token": p.get("token")})
                if not p.get("ok"):
                    return {"ok": False, "steps": steps, "issues": p.get("issues") or [], "lifecycle": self._lifecycle_view(body_id)}
            return {"ok": True, "steps": steps, "plan_hash": plan_hash, "artifact_hash": g.get("artifact_hash"),
                    "token": (p or {}).get("token"), "config_digest": _digest(self.session._safe_cfg()),
                    "lifecycle": self._lifecycle_view(body_id), "source": self.source,
                    "state": (p or {}).get("state")}
        except Exception as exc:
            return {"ok": False, "steps": steps, "issues": [f"{type(exc).__name__}: {exc}"],
                    "lifecycle": self._lifecycle_view(body_id)}

    def call(self, method: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        payload = payload or {}
        if method not in self.METHODS:
            return {"ok": False, "issues": [f"未知 Definition API 方法: {method}"]}
        if method == "createDefinition":
            return self.createDefinition(payload.get("body") or {})
        if method == "updateDefinition":
            return self.updateDefinition(str(payload.get("id") or ""), payload.get("patch") or {})
        if method == "deleteDefinition":
            return self.deleteDefinition(str(payload.get("id") or ""))
        if method == "validateDefinition":
            return self.validateDefinition(payload.get("id"))
        if method == "generateArtifacts":
            return self.generateArtifacts(payload.get("id"))
        if method == "testDefinition":
            return self.testDefinition(payload.get("id"))
        if method == "publishDefinition":
            return self.publishDefinition(payload.get("id"))
        if method == "archiveDefinition":
            return self.archiveDefinition(str(payload.get("id") or ""), str(payload.get("reason") or "archived"))
        if method == "getLifecycle":
            return self.getLifecycle(str(payload.get("id") or ""))
        if method == "runPipeline":
            return self.runPipeline(str(payload.get("body_id") or payload.get("id") or ""), payload.get("patch") or {},
                                    publish=bool(payload.get("publish", True)))
        return {"ok": False, "issues": [f"未实现方法: {method}"]}
