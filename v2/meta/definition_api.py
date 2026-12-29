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
               "getLifecycle", "runPipeline", "readDefinition", "searchDefinitions",
               "diffDefinitions", "proposeDefinition")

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

    @staticmethod
    def _version_no(key: str, body_id: str) -> int:
        if key == body_id:
            return 1
        prefix = f"{body_id}@v"
        if key.startswith(prefix):
            try:
                return int(key[len(prefix):])
            except ValueError:
                return 0
        return 0

    def _active_key(self, body_id: str) -> str | None:
        store = self._store()
        keys = [k for k in store.keys() if k == body_id or k.startswith(f"{body_id}@v")]
        if not keys:
            return None
        return max(keys, key=lambda k: self._version_no(k, body_id))

    def _active_state(self, body_id: str) -> str | None:
        key = self._active_key(body_id)
        return None if key is None else self._store().state(key)

    def _ensure_draft(self, body_id: str) -> dict[str, Any]:
        store = self._store()
        key = self._active_key(body_id)
        if key is None:
            body = self._current_body(body_id)
            if body is None:
                raise LifecycleError("GOV-LIFE-01", f"统一体不存在，无法登记 Draft: {body_id}")
            store.draft(body_id, body, actor=self.actor, source=self.source)
            return store.get(body_id) or {}
        return store.get(key) or {}

    def _new_draft_version(self, body_id: str, previous_state: str) -> dict[str, Any]:
        """已校验/发布/归档后的修改必须开启新版本 Draft，旧版本的验证与发布证据不得复用。"""
        store = self._store()
        key = self._active_key(body_id)
        version = self._version_no(key, body_id) + 1 if key else 1
        new_key = body_id if key is None else f"{body_id}@v{version}"
        body = self._current_body(body_id)
        if body is None:
            raise LifecycleError("GOV-LIFE-01", f"统一体不存在，无法登记新的 Draft: {body_id}")
        store.draft(new_key, body, actor=self.actor, source=self.source)
        return store.get(new_key) or {}

    def _transition_if(self, body_id: str, target: str, evidence: dict[str, Any]) -> dict[str, Any]:
        store = self._store()
        key = self._active_key(body_id)
        cur = store.state(key) if key else None
        if cur not in STATES:
            raise LifecycleError("GOV-LIFE-01", f"生命周期不存在: {body_id}")
        idx_cur, idx_tgt = STATES.index(cur), STATES.index(target)
        if idx_tgt <= idx_cur:
            return store.get(key) or {}
        # 不允许跳级：必须恰好下一态
        store.transition(key, target, evidence, actor=self.actor, source=self.source)
        return store.get(key) or {}

    def _current_version(self, body_id: str) -> int:
        key = self._active_key(body_id)
        return self._version_no(key, body_id) if key else 1

    def _check_expected(self, body_id: str, expected_version: Any) -> str | None:
        if expected_version is None:
            return None
        cur = self._current_version(body_id)
        try:
            exp = int(expected_version)
        except Exception:
            return f"GOV-VERSION-01: expectedVersion 非法: {expected_version!r}"
        if exp != cur:
            return f"GOV-VERSION-01: 乐观锁版本冲突 expectedVersion={exp} 当前版本={cur}"
        return None

    def _lifecycle_view(self, body_id: str) -> dict[str, Any]:
        store = self._store()
        key = self._active_key(body_id)
        if key is None:
            return {"state": None, "history": [], "version": None, "item_id": None}
        return {"state": store.state(key), "history": store.history(key),
                "version": self._version_no(key, body_id), "item_id": key}

    def _change_report(self, action: str, body_id: str, before: dict[str, Any] | None,
                       after: dict[str, Any] | None, *, reason: str,
                       before_state: dict[str, Any], after_state: dict[str, Any],
                       lifecycle_before: str | None, lifecycle_after: str | None) -> dict[str, Any]:
        keys = sorted(set((before or {}).keys()) | set((after or {}).keys()))
        diff: list[dict[str, Any]] = []
        for k in keys:
            bv = (before or {}).get(k); av = (after or {}).get(k)
            if bv != av:
                diff.append({"field": k, "before": copy.deepcopy(bv), "after": copy.deepcopy(av)})
        before_ok = before_state.get("validation") or {}
        after_ok = after_state.get("validation") or {}
        links = list(after_state.get("plan", {}).get("subscriptions") or [])
        touched = [x for x in links if x.get("body_id") == body_id or (before or {}).get("id") == body_id]
        risks: list[str] = []
        if action == "delete":
            risks.append("删除定义需确认生产引用与回滚点")
        if after is not None:
            if not after.get("ui"):
                risks.append("缺少 ui 描述")
            if before is not None and (before.get("subscribe") != after.get("subscribe") or before.get("produce") != after.get("produce")):
                risks.append("端口/流契约发生变化")
            if before is not None and (before.get("params") != after.get("params")):
                risks.append("参数变化需重新校验/测试")
        if not after_ok.get("ok", True):
            risks.append("当前候选校验未通过")
        if before_state.get("last_token") and action in ("update", "delete"):
            risks.append("已发布版本变更，需要新版本重走生命周期")
        return {
            "action": action,
            "body_id": body_id,
            "reason": reason or action,
            "diff": diff,
            "impact": {
                "plan_hash_before": before_ok.get("plan_hash"),
                "plan_hash_after": after_ok.get("plan_hash"),
                "lifecycle_before": lifecycle_before,
                "lifecycle_after": lifecycle_after,
                "affected_subscriptions": touched,
                "config_change_seq": after_state.get("change_seq"),
            },
            "risks": risks,
        }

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

    def updateDefinition(self, body_id: str, patch: dict[str, Any], reason: str = "",
                         expected_version: Any = None) -> dict[str, Any]:
        v_err = self._check_expected(body_id, expected_version)
        if v_err:
            return {"ok": False, "issues": [v_err], "lifecycle": self._lifecycle_view(body_id)}
        ai_err = self._check_ai_payload({"patch": patch, "reason": reason})
        if ai_err:
            return {"ok": False, "issues": [ai_err], "lifecycle": self._lifecycle_view(body_id)}
        if not isinstance(patch, dict) or set(patch) - ALLOWED_PATCH_KEYS:
            extra = sorted(set(patch) - ALLOWED_PATCH_KEYS) if isinstance(patch, dict) else []
            return {"ok": False, "issues": [f"patch 字段不在白名单: {extra}"], "lifecycle": self._lifecycle_view(body_id)}
        before_body = self._current_body(body_id)
        before_life = self._lifecycle_view(body_id)
        before_state = self.session.state()
        res = self.session.update_body(body_id, patch)
        if res.get("ok"):
            after_body = self._current_body(body_id)
            if before_life["state"] is None:
                self._ensure_draft(body_id)
            elif before_life["state"] == "Draft":
                self._store().amend_draft(before_life["item_id"], after_body, actor=self.actor, source=self.source)
            else:
                # 已校验/测试/发布/归档后的修改开启新版本 Draft，禁止复用旧版本证据。
                self._new_draft_version(body_id, before_life["state"])
        after_life = self._lifecycle_view(body_id)
        after_state = res.get("state") or self.session.state()
        change = self._change_report("update", body_id, before_body, self._current_body(body_id),
                                     reason=reason, before_state=before_state, after_state=after_state,
                                     lifecycle_before=before_life["state"], lifecycle_after=after_life["state"])
        if res.get("ok"):
            self.session._audit_event("definition_update", change)
        return {**res, "lifecycle": after_life, "change": change}

    def deleteDefinition(self, body_id: str, reason: str = "", expected_version: Any = None) -> dict[str, Any]:
        v_err = self._check_expected(body_id, expected_version)
        if v_err:
            return {"ok": False, "issues": [v_err], "lifecycle": self._lifecycle_view(body_id), "deleted": False}
        ai_err = self._check_ai_payload({"id": body_id, "reason": reason})
        if ai_err:
            return {"ok": False, "issues": [ai_err], "lifecycle": self._lifecycle_view(body_id), "deleted": False}
        before_body = self._current_body(body_id)
        before_life = self._lifecycle_view(body_id)
        if before_body is None:
            return {"ok": False, "issues": [f"统一体不存在: {body_id}"], "lifecycle": before_life, "deleted": False}
        # 软删除：必须已有完整生命周期证据并先 Archived，定义快照保留在归档库，再从活动配置移除。
        if before_life["state"] not in ("Published", "Archived"):
            return {"ok": False, "deleted": False,
                    "issues": [f"删除前必须先归档：当前生命周期 {before_life['state']}（只允许 Published→Archived 后软删除）"],
                    "lifecycle": before_life}
        before_state = self.session.state()
        if before_life["state"] == "Published":
            try:
                self._transition_if(body_id, "Archived", {"reason": reason or "deleted"})
            except LifecycleError as exc:
                return {"ok": False, "deleted": False, "issues": [str(exc)], "lifecycle": self._lifecycle_view(body_id)}
        archive_dir = Path(self.lifecycle_path).parent / f".{Path(self.lifecycle_path).stem}.archive"
        archive_dir.mkdir(parents=True, exist_ok=True)
        archive_path = archive_dir / f"{body_id}.v{before_life['version'] or 1}.json"
        archive_path.write_text(json.dumps({"body": before_body, "lifecycle": before_life,
                                            "reason": reason or "deleted"}, ensure_ascii=False, indent=2), encoding="utf-8")
        res = self.session.delete_body(body_id)
        deleted = self._current_body(body_id) is None
        after_life = self._lifecycle_view(body_id)
        after_state = res.get("state") or self.session.state()
        change = self._change_report("delete", body_id, before_body, None, reason=reason,
                                     before_state=before_state, after_state=after_state,
                                     lifecycle_before=before_life["state"], lifecycle_after=after_life["state"])
        change["archive_path"] = str(archive_path)
        if deleted:
            self.session._audit_event("definition_delete", change)
        return {**res, "deleted": deleted, "lifecycle": after_life, "change": change}

    def readDefinition(self, body_id: str) -> dict[str, Any]:
        body = self._current_body(body_id)
        if body is None:
            return {"ok": False, "issues": [f"统一体不存在: {body_id}"], "lifecycle": self._lifecycle_view(body_id)}
        return {"ok": True, "body": body, "lifecycle": self._lifecycle_view(body_id)}

    def searchDefinitions(self, query: str = "") -> dict[str, Any]:
        q = str(query or "").strip().lower()
        cfg = self.session._safe_cfg()
        results: list[dict[str, Any]] = []
        for b in cfg.get("bodies") or []:
            if not isinstance(b, dict):
                continue
            blob = json.dumps(b, ensure_ascii=False).lower()
            if not q or q in blob:
                results.append({"type": "body", "id": b.get("id"),
                                "title": (b.get("ui") or {}).get("title") or b.get("id"),
                                "lifecycle": self._lifecycle_view(str(b.get("id")))["state"]})
        for st in cfg.get("streams") or []:
            if isinstance(st, dict) and (not q or q in json.dumps(st, ensure_ascii=False).lower()):
                results.append({"type": "stream", "id": st.get("name")})
        return {"ok": True, "query": query, "results": results}

    def diffDefinitions(self, body_id: str, patch: dict[str, Any] | None = None) -> dict[str, Any]:
        before = self._current_body(body_id)
        if before is None:
            return {"ok": False, "issues": [f"统一体不存在: {body_id}"], "diff": []}
        patch = patch or {}
        if not isinstance(patch, dict) or set(patch) - ALLOWED_PATCH_KEYS:
            extra = sorted(set(patch) - ALLOWED_PATCH_KEYS) if isinstance(patch, dict) else []
            return {"ok": False, "issues": [f"patch 字段不在白名单: {extra}"], "diff": []}
        after = copy.deepcopy(before); after.update(copy.deepcopy(patch))
        diff = []
        for k in sorted(set(before) | set(after)):
            if before.get(k) != after.get(k):
                diff.append({"field": k, "before": copy.deepcopy(before.get(k)), "after": copy.deepcopy(after.get(k))})
        return {"ok": True, "body_id": body_id, "diff": diff, "before_digest": _digest(before), "after_digest": _digest(after)}

    def proposeDefinition(self, body_id: str, patch: dict[str, Any], reason: str = "") -> dict[str, Any]:
        """AI 提议只读：输出白名单校验后的 diff 与摘要，不直接写配置/产物。"""
        ai_err = self._check_ai_payload({"id": body_id, "patch": patch, "reason": reason})
        if ai_err:
            return {"ok": False, "proposed": False, "issues": [ai_err]}
        d = self.diffDefinitions(body_id, patch)
        if not d.get("ok"):
            return {"ok": False, "proposed": False, "issues": d.get("issues") or []}
        prop = {"proposal_id": _digest({"body_id": body_id, "patch": patch, "reason": reason})[:16],
                "body_id": body_id, "patch": patch, "reason": reason, "diff": d["diff"],
                "before_digest": d["before_digest"], "after_digest": d["after_digest"], "applied": False}
        self.session._audit_event("definition_propose", {k: prop[k] for k in ("proposal_id", "body_id", "reason")})
        return {"ok": True, "proposed": True, "proposal": prop}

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
            cur = self._active_state(body_id)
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
            cur = self._active_state(body_id)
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
            cur = self._active_state(body_id)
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
            return self.updateDefinition(str(payload.get("id") or ""), payload.get("patch") or {},
                                         str(payload.get("reason") or ""),
                                         payload.get("expectedVersion", payload.get("expected_version")))
        if method == "deleteDefinition":
            return self.deleteDefinition(str(payload.get("id") or ""), str(payload.get("reason") or ""),
                                         payload.get("expectedVersion", payload.get("expected_version")))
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
        if method == "readDefinition":
            return self.readDefinition(str(payload.get("id") or payload.get("body_id") or ""))
        if method == "searchDefinitions":
            return self.searchDefinitions(str(payload.get("query") or payload.get("q") or ""))
        if method == "diffDefinitions":
            return self.diffDefinitions(str(payload.get("id") or payload.get("body_id") or ""),
                                        payload.get("patch") or {})
        if method == "proposeDefinition":
            return self.proposeDefinition(str(payload.get("id") or payload.get("body_id") or ""),
                                          payload.get("patch") or {}, str(payload.get("reason") or ""))
        return {"ok": False, "issues": [f"未实现方法: {method}"]}
