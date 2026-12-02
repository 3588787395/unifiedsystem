# -*- coding: utf-8 -*-
"""任务 3（v3-7 P3/H33 协作）：协作体（网关面）。

任务/变更集/锁定/批注唯一状态源（doc C §9 协作角色；spec §3 协作面）。
单一请求通道 sys.collab（config.graph.COLLAB_STREAM；kind 全集
COLLAB_KINDS）；产出 collab.changed 由 run.py _drain_collab 直投
sys.lifecycle（审计体每操作一行留痕），不回投本流。

契约（与三装配体同口径）：
- 构造零 I/O、初始体态恒零（快照确定性，tests/test_m6.py 恢复逐字节一致）；
- 体态纯 JSON（seq/comments/tasks/changesets/locks/history 六键）——
  persist 分片 / restore 回填零特判（体态即接口，H33 判据 4 体态往返）；
- 拒绝路径不抛异常：产出 ok=False 结果事件（error_kind ∈
  validation/conflict/transition/not_found——HTTP 层同词汇映射）；
- 每请求恰产一事件（meta.request 请求关联，_collab_response 同
  _lifecycle_response 先例）；未知 kind 忽略返回 None（六体链容错同口径）。
"""

from __future__ import annotations

from config.graph import COLLAB_KINDS, COLLAB_STREAM, LIFECYCLE_STREAM
from engine.body import Body
from engine.envelope import new_event

# 任务状态机：open →（指派）assigned →（推进）done（done 为终态）。
TASK_NEXT = {"open": "assigned", "assigned": "done"}
# 变更集审查决策（协作面两键；四决策全口径在审查对话框）。
CHANGESET_DECISIONS = ("approve", "reject")


def _text(value, limit: int = 200) -> str:
    """协作面文本归一：str 化、去首尾空白、截断（体态确定性）。"""
    return str(value or "").strip()[:limit]


def _revision(value) -> int:
    """版本号归一：非负 int（非数字/负数 → -1，validation 拒绝）。"""
    try:
        rev = int(value)
    except (TypeError, ValueError):
        return -1
    return rev if rev >= 0 else -1


class CollaborationBody(Body):
    """协作体：任务/变更集/锁定/批注（sys.collab 单一请求通道）。"""

    def __init__(self):
        super().__init__(
            id="collab",
            subscribe=[COLLAB_STREAM],
            produce=[LIFECYCLE_STREAM],
            state={
                "seq": 0,
                "comments": {},
                "tasks": {},
                "changesets": {},
                "locks": {},
                "history": [],
            },
            fn=self._apply,
            label="协作体",
        )

    # ---- 内部工具 -------------------------------------------------------
    def _next_id(self, prefix: str) -> str:
        self.state["seq"] = int(self.state.get("seq") or 0) + 1
        return "%s%d" % (prefix, self.state["seq"])

    def _note(self, action: str, operator: str, detail: dict) -> None:
        self.state["history"].append(
            {"action": action, "by": operator, "detail": dict(detail)}
        )

    @staticmethod
    def _reject(action: str, error_kind: str, error: str, **extra):
        payload = {
            "ok": False,
            "action": action,
            "error_kind": error_kind,
            "error": error,
        }
        payload.update(extra)
        return payload

    # ---- 请求处理 -------------------------------------------------------
    def _apply(self, state, events):
        """批处理入口（engine._deliver 契约：fn(state, events) → (state, out)）。

        每事件恰产一 collab.changed 结果事件（meta.request 请求关联）；
        未知 kind 跳过（六体链容错同口径）；拒绝路径不抛异常（ok=False
        结果事件，error_kind ∈ validation/conflict/transition/not_found）。
        """
        self.state = state
        results = []
        for event in events:
            kind = event.kind
            if kind not in COLLAB_KINDS:
                continue
            payload = dict(event.payload or {})
            # 操作者经 meta 透传（registry 先例：meta.operator——payload 不重复）
            operator = _text((event.meta or {}).get("operator"), 80) or "workbench"
            handler = getattr(self, "_op_" + kind, None)
            if handler is None:
                result = self._reject(kind, "validation", "未知协作请求 %r" % kind)
            else:
                result = handler(payload, operator, event)
            subject = _text(payload.get("id") or payload.get("def_id"))
            results.append(
                new_event(
                    "Evt",
                    "collab.changed",
                    subject,
                    result,
                    {"source": "collab", "operator": operator, "request": event.id},
                    ts=event.ts,
                )
            )
        return (self.state, results)

    # 锁定/解锁：编辑锁（patch/publish 前置检查读 locks；乐观锁兜底不变）。
    def _op_lock(self, payload, operator, event):
        def_id = _text(payload.get("id"))
        if not def_id:
            return self._reject("lock", "validation", "锁定对象 id 不能为空")
        locks = self.state["locks"]
        held = locks.get(def_id) or {}
        holder = _text(held.get("holder"), 80)
        if holder and holder != operator:
            return self._reject(
                "lock",
                "conflict",
                "定义 %s 已被 %s 锁定" % (def_id, holder),
                locked_by=holder,
            )
        if not holder:
            locks[def_id] = {"holder": operator, "acquired_at": float(event.ts)}
            self._note("lock", operator, {"id": def_id})
        return {
            "ok": True,
            "action": "lock",
            "id": def_id,
            "holder": operator,
            "already": bool(holder),
        }

    def _op_unlock(self, payload, operator, event):
        def_id = _text(payload.get("id"))
        if not def_id:
            return self._reject("unlock", "validation", "解锁对象 id 不能为空")
        locks = self.state["locks"]
        held = locks.get(def_id) or {}
        holder = _text(held.get("holder"), 80)
        if holder and holder != operator:
            return self._reject(
                "unlock",
                "conflict",
                "定义 %s 由 %s 持锁，仅持锁人可解锁" % (def_id, holder),
                locked_by=holder,
            )
        if holder:
            del locks[def_id]
            self._note("unlock", operator, {"id": def_id})
        return {"ok": True, "action": "unlock", "id": def_id, "already": not holder}

    # 批注：按定义追加（审查「转任务」来源即此处批注/审查批注）。
    def _op_comment_add(self, payload, operator, event):
        def_id = _text(payload.get("id"))
        text = _text(payload.get("text"))
        if not def_id:
            return self._reject("comment_add", "validation", "批注对象 id 不能为空")
        if not text:
            return self._reject("comment_add", "validation", "批注文本不能为空")
        comment_id = self._next_id("c")
        self.state["comments"].setdefault(def_id, []).append(
            {
                "comment_id": comment_id,
                "text": text,
                "operator": operator,
                "at": float(event.ts),
            }
        )
        self._note("comment_add", operator, {"id": def_id, "comment_id": comment_id})
        return {"ok": True, "action": "comment_add", "id": def_id, "comment_id": comment_id}

    # 任务：open → assigned → done；source/source_comment_id 记审查转任务溯源。
    def _op_task_create(self, payload, operator, event):
        def_id = _text(payload.get("def_id"))
        title = _text(payload.get("title"))
        if not def_id:
            return self._reject("task_create", "validation", "任务对象 def_id 不能为空")
        if not title:
            return self._reject("task_create", "validation", "任务标题不能为空")
        task_id = self._next_id("t")
        self.state["tasks"][task_id] = {
            "id": task_id,
            "def_id": def_id,
            "title": title,
            "status": "open",
            "assignee": "",
            "source": _text(payload.get("source"), 60) or "workbench",
            "source_comment_id": _text(payload.get("source_comment_id"), 40),
            "created_by": operator,
            "created_at": float(event.ts),
            "history": [{"at": float(event.ts), "action": "create", "by": operator}],
        }
        self._note("task_create", operator, {"task_id": task_id, "def_id": def_id})
        return {
            "ok": True,
            "action": "task_create",
            "task_id": task_id,
            "def_id": def_id,
            "status": "open",
        }

    def _op_task_assign(self, payload, operator, event):
        task_id = _text(payload.get("id"))
        task = self.state["tasks"].get(task_id)
        if task is None:
            return self._reject("task_assign", "not_found", "任务 %s 不存在" % task_id)
        if str(task.get("status")) != "open":
            return self._reject(
                "task_assign",
                "transition",
                "任务 %s 状态 %s 不可指派（须 open）" % (task_id, task.get("status")),
            )
        assignee = _text(payload.get("assignee"), 80)
        if not assignee:
            return self._reject("task_assign", "validation", "指派对象 assignee 不能为空")
        task["assignee"] = assignee
        task["status"] = "assigned"
        task["history"].append(
            {"at": float(event.ts), "action": "assign", "by": operator, "assignee": assignee}
        )
        self._note("task_assign", operator, {"task_id": task_id, "assignee": assignee})
        return {
            "ok": True,
            "action": "task_assign",
            "task_id": task_id,
            "status": "assigned",
            "assignee": assignee,
        }

    def _op_task_transition(self, payload, operator, event):
        task_id = _text(payload.get("id"))
        task = self.state["tasks"].get(task_id)
        if task is None:
            return self._reject("task_transition", "not_found", "任务 %s 不存在" % task_id)
        status = str(task.get("status"))
        if status not in TASK_NEXT:
            return self._reject(
                "task_transition",
                "transition",
                "任务 %s 状态 %s 不可推进（终态/非法）" % (task_id, status),
            )
        task["status"] = TASK_NEXT[status]
        task["history"].append(
            {
                "at": float(event.ts),
                "action": "transition",
                "by": operator,
                "from": status,
                "to": task["status"],
            }
        )
        self._note("task_transition", operator, {"task_id": task_id, "to": task["status"]})
        return {
            "ok": True,
            "action": "task_transition",
            "task_id": task_id,
            "status": task["status"],
        }

    # 变更集：registered →（审查）approved/rejected →（合并）merged。
    def _op_changeset_register(self, payload, operator, event):
        items_raw = payload.get("items")
        if not isinstance(items_raw, (list, tuple)) or not items_raw:
            return self._reject(
                "changeset_register",
                "validation",
                "变更集 items 不能为空（[{def_id, from_rev, to_rev}]）",
            )
        items = []
        for raw in items_raw:
            if not isinstance(raw, dict):
                return self._reject(
                    "changeset_register", "validation", "变更集条目必须是对象"
                )
            def_id = _text(raw.get("def_id"))
            from_rev = _revision(raw.get("from_rev"))
            to_rev = _revision(raw.get("to_rev"))
            if not def_id or from_rev < 0 or to_rev < 0 or from_rev >= to_rev:
                return self._reject(
                    "changeset_register",
                    "validation",
                    "变更集条目非法：%r（须 def_id 非空、0<=from_rev<to_rev）" % (raw,),
                )
            items.append({"def_id": def_id, "from_rev": from_rev, "to_rev": to_rev})
        cs_id = self._next_id("cs")
        self.state["changesets"][cs_id] = {
            "id": cs_id,
            "items": items,
            "status": "registered",
            "reviewer": "",
            "created_by": operator,
            "created_at": float(event.ts),
            "history": [
                {
                    "at": float(event.ts),
                    "action": "register",
                    "by": operator,
                    "item_count": len(items),
                }
            ],
        }
        self._note(
            "changeset_register", operator, {"changeset_id": cs_id, "item_count": len(items)}
        )
        return {
            "ok": True,
            "action": "changeset_register",
            "changeset_id": cs_id,
            "status": "registered",
            "item_count": len(items),
        }

    def _op_changeset_review(self, payload, operator, event):
        cs_id = _text(payload.get("id"))
        cs = self.state["changesets"].get(cs_id)
        if cs is None:
            return self._reject("changeset_review", "not_found", "变更集 %s 不存在" % cs_id)
        if str(cs.get("status")) != "registered":
            return self._reject(
                "changeset_review",
                "transition",
                "变更集 %s 状态 %s 不可审查（须 registered）" % (cs_id, cs.get("status")),
            )
        decision = _text(payload.get("decision"), 20)
        if decision not in CHANGESET_DECISIONS:
            return self._reject(
                "changeset_review",
                "validation",
                "审查决策须为 %s（收到 %r）" % ("/".join(CHANGESET_DECISIONS), decision),
            )
        cs["status"] = "approved" if decision == "approve" else "rejected"
        cs["reviewer"] = operator
        cs["history"].append(
            {"at": float(event.ts), "action": "review", "by": operator, "decision": decision}
        )
        self._note("changeset_review", operator, {"changeset_id": cs_id, "decision": decision})
        return {
            "ok": True,
            "action": "changeset_review",
            "changeset_id": cs_id,
            "status": cs["status"],
            "decision": decision,
        }

    # 合并终迁：逐项落盘由网关 collab_merge 经 definition_http 管道完成
    # （definitions/ 唯一写者口径），本 op 只落状态终迁（applied 溯源入 history）。
    def _op_changeset_merge(self, payload, operator, event):
        cs_id = _text(payload.get("id"))
        cs = self.state["changesets"].get(cs_id)
        if cs is None:
            return self._reject("changeset_merge", "not_found", "变更集 %s 不存在" % cs_id)
        if str(cs.get("status")) != "approved":
            return self._reject(
                "changeset_merge",
                "transition",
                "变更集 %s 状态 %s 不可合并（须 approved）" % (cs_id, cs.get("status")),
            )
        cs["status"] = "merged"
        applied = payload.get("applied")
        cs["history"].append(
            {
                "at": float(event.ts),
                "action": "merge",
                "by": operator,
                "applied": list(applied) if isinstance(applied, (list, tuple)) else [],
            }
        )
        self._note("changeset_merge", operator, {"changeset_id": cs_id})
        return {
            "ok": True,
            "action": "changeset_merge",
            "changeset_id": cs_id,
            "status": "merged",
        }
