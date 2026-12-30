"""人机协作主入口工作流（H1–H25）：生成/测试/审查/审计/协作/AI/搜索/撤销重做/布局。"""
from __future__ import annotations

import copy
import difflib
import json
import time
from pathlib import Path
from typing import Any

import yaml

from .program_meta import ProgramMeta


def _body_summary(body: dict[str, Any]) -> dict[str, Any]:
    return {k: body.get(k) for k in ("id", "role", "version", "fn", "params", "modules", "subscribe", "produce", "timer", "ui", "children")}


class InterfaceOpsMixin:
    # ---------------- 撤销重做（按候选目录整树快照） ----------------
    def _audit_file(self) -> Path:
        return Path(self.config_dir).parent / ".workbench" / "audit-timeline.jsonl"

    def _load_persisted_audit(self) -> list[dict[str, Any]]:
        path = self._audit_file()
        if not path.exists():
            return []
        rows: list[dict[str, Any]] = []
        try:
            for line in path.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except Exception:
                    continue
                if isinstance(row, dict):
                    rows.append(row)
        except Exception:
            return []
        return rows

    def _ensure_ui(self) -> None:
        if not hasattr(self, "_undo"):
            self._undo: list[dict[str, bytes]] = []
            self._redo: list[dict[str, bytes]] = []
            persisted = self._load_persisted_audit()
            self._audit: list[dict[str, Any]] = persisted[-500:]
            self._audit_seq = max([int(r.get("seq") or 0) for r in persisted] or [0])
            self._rejected_ai: set[str] = set()
            self._last_generate: dict[str, Any] | None = None
            self._generate_history: list[dict[str, Any]] = []
            self._ui_tmp = Path(self.candidate.dir).parent / ".workbench-gen"

    def _snapshot_tree(self) -> dict[str, bytes]:
        root = Path(self.candidate.dir)
        return {str(p.relative_to(root)): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}

    def _restore_tree(self, snap: dict[str, bytes]) -> None:
        root = Path(self.candidate.dir)
        for p in sorted(root.rglob("*"), reverse=True):
            if p.is_file():
                p.unlink()
            elif p.is_dir():
                try:
                    p.rmdir()
                except OSError:
                    pass
        for rel, data in snap.items():
            target = root / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)

    def _push_undo(self) -> None:
        self._ensure_ui()
        self._undo.append(self._snapshot_tree())
        self._undo = self._undo[-50:]
        self._redo = []

    def undo(self) -> dict[str, Any]:
        self._ensure_ui()
        if not self._undo:
            return {"ok": False, "issues": ["无可撤销操作"], "state": self.state()}
        self._redo.append(self._snapshot_tree())
        self._restore_tree(self._undo.pop())
        self._audit_event("undo", {})
        return {"ok": True, "issues": [], "state": self._publish_config_change()}

    def redo(self) -> dict[str, Any]:
        self._ensure_ui()
        if not self._redo:
            return {"ok": False, "issues": ["无可重做操作"], "state": self.state()}
        self._undo.append(self._snapshot_tree())
        self._restore_tree(self._redo.pop())
        self._audit_event("redo", {})
        return {"ok": True, "issues": [], "state": self._publish_config_change()}

    # ---------------- 审计时间线 ----------------
    def _audit_event(self, action: str, detail: dict[str, Any] | None = None) -> None:
        self._ensure_ui()
        seq = max(self._audit_seq, max([int(r.get("seq") or 0) for r in self._audit] or [0])) + 1
        row = {"seq": seq, "ts": time.time(), "action": action, "detail": copy.deepcopy(detail or {})}
        self._audit.append(row)
        self._audit = self._audit[-500:]
        self._audit_seq = seq
        path = self._audit_file()
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")

    def audit(self, action: str | None = None, limit: int = 100) -> dict[str, Any]:
        """只读回放审计时间线：从持久 JSONL 重载，跨进程/跨会话可追溯。"""
        self._ensure_ui()
        persisted = self._load_persisted_audit()
        rows_all = persisted if persisted else list(self._audit)
        rows = [r for r in rows_all if not action or r.get("action") == action]
        return {"ok": True, "total": len(rows_all), "rows": rows[-limit:],
                "actions": sorted({r["action"] for r in rows_all}),
                "replayed_from": str(self._audit_file()) if persisted else None}

    # ---------------- 生成面板：产物预览 + 哈希 + diff ----------------
    def generate_preview(self) -> dict[str, Any]:
        self._ensure_ui()
        meta = ProgramMeta(self.candidate.dir, programs_dir=self.programs_dir, artifact_dir=self._ui_tmp)
        g = meta.generate()
        if not g.get("ok"):
            self._audit_event("generate", {"ok": False})
            return {"ok": False, "issues": g.get("problems") or ["生成失败"], "state": self.state()}
        manifest = g.get("manifest") or {}
        prev = self._last_generate
        prev_manifest = getattr(self, "_last_generate_manifest", None) or (prev or {}).get("manifest")
        diff: list[str] = []
        if prev_manifest:
            diff = list(difflib.unified_diff(
                json.dumps(prev_manifest, ensure_ascii=False, indent=2, sort_keys=True).splitlines(),
                json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True).splitlines(),
                fromfile="previous", tofile="current", lineterm=""))[:200]
        row = {"ok": True, "artifact_hash": g["artifact_hash"], "plan_hash": g.get("plan_hash"),
               "path": g.get("path"), "manifest": manifest, "diff": diff,
               "files": [{"name": Path(g["path"]).name if g.get("path") else "memory", "sha256": g["artifact_hash"],
                          "bytes": len(g.get("artifact_bytes") or b""), "preview": (g.get("artifact_bytes") or b"").decode("utf-8")[:2000]}],
               "summary": {"units": len(manifest.get("units") or []), "streams": len(manifest.get("streams") or []),
                           "views": len(manifest.get("views") or [])}}
        self._last_generate = row
        self._last_generate_manifest = manifest
        self._generate_history.append({"artifact_hash": row["artifact_hash"], "plan_hash": row["plan_hash"], "ts": time.time()})
        self._generate_history = self._generate_history[-50:]
        self._audit_event("generate", {"artifact_hash": row["artifact_hash"], "plan_hash": row["plan_hash"]})
        return {**row, "state": self.state()}

    # ---------------- 审查面板：定义 diff / 生成 diff / 风险 ----------------
    def review(self) -> dict[str, Any]:
        self._ensure_ui()
        from .config_loader import load_config
        active = load_config(self.config_dir).get("bodies") or []
        cand = self.candidate.validate()
        cand_cfg = cand.get("cfg") if cand.get("ok") else self._safe_cfg()
        cand_bodies = cand_cfg.get("bodies") or []
        a = {b.get("id"): b for b in active if isinstance(b, dict)}
        c = {b.get("id"): b for b in cand_bodies if isinstance(b, dict)}
        definition_diff: list[dict[str, Any]] = []
        for bid in sorted(set(a) | set(c)):
            if bid not in a:
                definition_diff.append({"id": bid, "change": "added"})
            elif bid not in c:
                definition_diff.append({"id": bid, "change": "removed"})
            else:
                left = yaml.safe_dump(_body_summary(a[bid]), allow_unicode=True, sort_keys=True).splitlines()
                right = yaml.safe_dump(_body_summary(c[bid]), allow_unicode=True, sort_keys=True).splitlines()
                if left != right:
                    definition_diff.append({"id": bid, "change": "modified",
                                            "diff": list(difflib.unified_diff(left, right, fromfile="active", tofile="candidate", lineterm=""))[:120]})
        gen_diff = []
        if len(self._generate_history) >= 2:
            p, q = self._generate_history[-2], self._generate_history[-1]
            gen_diff = [{"from": p["artifact_hash"], "to": q["artifact_hash"], "changed": p["artifact_hash"] != q["artifact_hash"]}]
        risks: list[str] = []
        if not cand.get("ok"):
            risks.extend(f"校验失败: {i}" for i in (cand.get("issues") or [])[:5])
        for b in cand_bodies:
            if isinstance(b, dict):
                if not b.get("ui"):
                    risks.append(f"RISK-UI: {b.get('id')} 缺 ui 描述")
                mods = b.get("modules") or {}
                off = [k for k, v in mods.items() if v is False] if isinstance(mods, dict) else []
                if off:
                    risks.append(f"RISK-MODULE: {b.get('id')} 关闭模块 {off}")
                if not (b.get("test_suite") or b.get("test") or {}):
                    risks.append(f"RISK-TEST: {b.get('id')} 未定义自测用例")
        if len(cand_bodies) > 8:
            risks.append("RISK-SCALE: 顶层统一体超过 8 个")
        self._audit_event("review", {"definition_changes": len(definition_diff), "risks": len(risks)})
        return {"ok": bool(cand.get("ok")), "issues": cand.get("issues") or [], "definition_diff": definition_diff,
                "generate_diff": gen_diff, "risks": risks, "state": self.state()}

    # ---------------- 测试面板：分层用例结果 ----------------
    def test_layers(self) -> dict[str, Any]:
        self._ensure_ui()
        meta = ProgramMeta(self.candidate.dir, programs_dir=self.programs_dir)
        t = meta.test()
        layers: list[dict[str, Any]] = []
        if t.get("ok"):
            for bid, ok in sorted((t.get("snapshot_roundtrip") or {}).items()):
                layers.append({"layer": "单元快照往返", "name": bid, "ok": bool(ok), "detail": "snapshot bytes 往返一致" if ok else "字节不一致"})
            layers.append({"layer": "契约/删除", "name": "remove_all", "ok": bool(t.get("removed_all")),
                           "detail": f"removed={t.get('removed')}"})
            layers.append({"layer": "完成六件事", "name": "pipeline", "ok": True, "detail": "ProgramMeta.test 全部通过"})
        else:
            layers.append({"layer": "契约", "name": "ProgramMeta.test", "ok": False, "detail": str(t.get("problems"))})
        self._audit_event("test", {"ok": bool(t.get("ok")), "cases": len(layers)})
        return {"ok": bool(t.get("ok")), "problems": t.get("problems") or [], "layers": layers, "state": self.state()}

    # ---------------- 协作：评论/任务/变更集/锁定 ----------------
    def _collab_path(self) -> Path:
        return Path(self.candidate.dir) / "collab.json"

    def _collab_load(self) -> dict[str, Any]:
        p = self._collab_path()
        if p.is_file():
            try:
                return json.loads(p.read_text(encoding="utf-8"))
            except Exception:
                pass
        return {"comments": [], "tasks": [], "changesets": [], "lock": None}

    def _collab_save(self, data: dict[str, Any]) -> None:
        self._collab_path().write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    def collab(self, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        self._ensure_ui()
        data = self._collab_load()
        payload = payload or {}
        action = payload.get("action")
        if action is None:
            return {"ok": True, **data, "state": self.state()}
        if action == "comment":
            row = {"id": f"c{len(data['comments']) + 1}", "body_id": payload.get("body_id"),
                   "author": str(payload.get("author") or "用户"), "text": str(payload.get("text") or ""), "ts": time.time()}
            if not row["text"]:
                return {"ok": False, "issues": ["评论内容不能为空"], "state": self.state()}
            data["comments"].append(row)
        elif action == "task":
            row = {"id": f"t{len(data['tasks']) + 1}", "title": str(payload.get("title") or ""),
                   "body_id": payload.get("body_id"), "status": "open", "ts": time.time()}
            if not row["title"]:
                return {"ok": False, "issues": ["任务标题不能为空"], "state": self.state()}
            data["tasks"].append(row)
        elif action == "task_status":
            tid = payload.get("id"); status = payload.get("status") or "done"
            hit = next((t for t in data["tasks"] if t.get("id") == tid), None)
            if hit is None:
                return {"ok": False, "issues": [f"任务不存在: {tid}"], "state": self.state()}
            hit["status"] = status
        elif action == "changeset":
            self._push_undo()
            data["changesets"].append({"id": f"cs{len(data['changesets']) + 1}", "name": str(payload.get("name") or "变更集"),
                                       "seq": self.change_seq, "ts": time.time()})
        elif action == "lock":
            holder = str(payload.get("holder") or "用户")
            data["lock"] = {"holder": holder, "ts": time.time()}
        elif action == "unlock":
            data["lock"] = None
        else:
            return {"ok": False, "issues": [f"未知协作操作: {action}"], "state": self.state()}
        self._collab_save(data)
        self._audit_event(f"collab.{action}", {"body_id": payload.get("body_id")})
        return {"ok": True, **data, "state": self.state()}

    # ---------------- AI 辅助面板：建议/采纳/拒绝（只改定义） ----------------
    def ai_suggest(self) -> dict[str, Any]:
        self._ensure_ui()
        st = self.state()
        suggestions: list[dict[str, Any]] = []
        for b in st.get("bodies") or []:
            if not isinstance(b, dict):
                continue
            bid = b.get("id")
            if not b.get("ui"):
                suggestions.append({"id": f"ai-ui-{bid}", "title": f"为 {bid} 补充 UI 描述", "reason": "ui 必填",
                                    "body_id": bid, "patch": {"ui": {"title": str(bid), "role": b.get("role") or "统一体"}}})
            params = b.get("params") or {}
            limit = params.get("limit")
            if isinstance(limit, (int, float)) and limit <= 0:
                suggestions.append({"id": f"ai-limit-{bid}", "title": f"将 {bid} 的 limit 调整为 8", "reason": "窗口参数必须为正",
                                    "body_id": bid, "patch": {"params": {**params, "limit": 8}}})
            mods = b.get("modules") or {}
            if isinstance(mods, dict) and mods.get("view") is True and mods.get("produce") is False:
                suggestions.append({"id": f"ai-mod-{bid}", "title": f"为 {bid} 打开 produce 模块", "reason": "view 依赖 produce",
                                    "body_id": bid, "patch": {"modules": {**mods, "produce": True}}})
        if not st.get("validation", {}).get("ok"):
            suggestions.append({"id": "ai-validate", "title": "按校验问题生成候选修正", "reason": "当前候选校验未通过",
                                "body_id": None, "patch": {}})
        return {"ok": True, "suggestions": [s for s in suggestions if s["id"] not in self._rejected_ai],
                "rejected": sorted(self._rejected_ai)}

    def ai_apply(self, sid: str) -> dict[str, Any]:
        self._ensure_ui()
        sug = next((s for s in self.ai_suggest()["suggestions"] if s["id"] == sid), None)
        if sug is None:
            return {"ok": False, "issues": [f"建议不存在: {sid}"], "state": self.state()}
        bid = sug.get("body_id")
        if not bid or not sug.get("patch"):
            return {"ok": False, "issues": ["该建议无可应用的定义 patch"], "state": self.state()}
        res = self.update_body(bid, sug["patch"])
        self._audit_event("ai.apply", {"id": sid, "body_id": bid})
        return res

    def ai_reject(self, sid: str) -> dict[str, Any]:
        self._ensure_ui()
        self._rejected_ai.add(sid)
        self._audit_event("ai.reject", {"id": sid})
        return {"ok": True, "rejected": sorted(self._rejected_ai), "state": self.state()}

    # ---------------- 命令面板 / 全局搜索 ----------------
    def search(self, q: str) -> dict[str, Any]:
        st = self.state()
        needle = str(q or "").strip().lower()
        out: list[dict[str, Any]] = []
        if not needle:
            return {"ok": True, "results": []}
        for b in st.get("bodies") or []:
            if not isinstance(b, dict):
                continue
            hay = json.dumps(b, ensure_ascii=False).lower()
            if needle in hay:
                out.append({"type": "body", "id": b.get("id"), "label": f"统一体 {b.get('id')} · {b.get('role')}", "action": "select"})
        for s in st.get("streams") or []:
            if isinstance(s, dict) and needle in json.dumps(s, ensure_ascii=False).lower():
                out.append({"type": "stream", "id": s.get("name"), "label": f"流 {s.get('name')} · {s.get('schema')}", "action": "info"})
        for d in st.get("design") or {}:
            vals = st["design"].get(d)
            if d == "refactor_log":
                continue
            for name in vals or []:
                if needle in str(name).lower():
                    out.append({"type": "artifact", "id": name, "label": f"设计资源 {d}/{name}", "action": "info"})
        for row in self.audit().get("rows") or []:
            if needle in json.dumps(row, ensure_ascii=False).lower():
                out.append({"type": "audit", "id": row.get("seq"), "label": f"审计 #{row.get('seq')} {row.get('action')}", "action": "audit"})
        return {"ok": True, "results": out[:40]}

    # ---------------- 布局持久化（服务端） ----------------
    def layout(self, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        self._ensure_ui()
        path = Path(self.candidate.dir) / "layout.json"
        if payload is None:
            data = {}
            if path.is_file():
                try:
                    data = json.loads(path.read_text(encoding="utf-8"))
                except Exception:
                    data = {}
            return {"ok": True, "layout": data, "state": self.state()}
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        self._audit_event("layout.save", {"keys": sorted(payload)})
        return {"ok": True, "layout": payload, "state": self.state()}
