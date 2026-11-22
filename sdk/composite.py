"""复合统一体：折叠态下由父体递归调用子体并按 dispatch 表路由事件。

子体不独立订阅、不独立注册定时；父体订阅是子体订阅的并集，
父体产出是子体产出的并集。子体 state 由父体 state 的 children 段承载。
"""

from __future__ import annotations

import copy
import threading
from collections import deque

from engine.body import Body

# 定时代理 kind 的分隔符：实际注册 kind = "<child_id>::<kind>"
PROXY_SEP = "::"


def _union(items) -> list:
    """按出现顺序去重合并流名列表。"""
    seen = set()
    out = []
    for item in items:
        name = str(item)
        if name in seen:
            continue
        seen.add(name)
        out.append(name)
    return out


def _normalize_rule(rule: dict) -> dict:
    """把 dispatch 规则统一为 child/kinds/subjects 三个字段。"""
    if not isinstance(rule, dict) or not rule.get("child"):
        raise ValueError("dispatch 规则必须含 child: %r" % (rule,))
    kinds = rule.get("kinds")
    subjects = rule.get("subjects")
    return {
        "child": str(rule["child"]),
        "kinds": None if kinds is None else [str(k) for k in kinds],
        "subjects": None if subjects is None else [str(s) for s in subjects],
    }


class CompositeBody(Body):
    """折叠态复合统一体：引擎只调用本体 fn，递归在内部完成。"""

    def __init__(
        self,
        body_id,
        children,
        dispatch,
        folded=True,
        label="",
        local_state=None,
        timers=None,
    ):
        if not children:
            raise ValueError("复合统一体必须至少包含一个子体: %s" % body_id)
        self.children = list(children)
        self.child_table = {child.id: child for child in self.children}
        if len(self.child_table) != len(self.children):
            raise ValueError("复合统一体子体 id 重复: %s" % body_id)
        self.dispatch = [_normalize_rule(rule) for rule in (dispatch or [])]
        for rule in self.dispatch:
            if rule["child"] not in self.child_table:
                raise ValueError(
                    "dispatch 指向不存在的子体: %s → %s" % (body_id, rule["child"])
                )
        self.folded = bool(folded)
        self.local_state = copy.deepcopy(local_state or {})
        self.timers = [dict(item) for item in (timers or [])]
        self.timer_proxy: dict[str, dict] = {}
        self.child_ids = [child.id for child in self.children]
        self.leaf_label = label or body_id

        # 定时代理映射：代理 kind → 真实子体与原始 kind
        for spec in self.timers:
            child_id = str(spec.get("child") or spec.get("body_id") or body_id)
            kind = str(spec["kind"])
            if self.folded:
                proxy = "%s%s%s" % (child_id, PROXY_SEP, kind)
                self.timer_proxy[proxy] = {"child": child_id, "kind": kind}
            else:
                self.timer_proxy[kind] = {"child": child_id, "kind": kind}

        # 折叠态订阅/产出取子体并集；父体可额外声明（timers 产生 timer.ticks 订阅）
        subscribe = _union(
            [name for child in self.children for name in child.subscribe]
        )
        produce = _union([name for child in self.children for name in child.produce])
        if self.folded and self.timers:
            subscribe = _union(subscribe + ["timer.ticks"])

        state = {"children": {}, "routed": 0, "unmatched": 0}
        for child in self.children:
            state["children"][child.id] = copy.deepcopy(child.state)
        state.update(copy.deepcopy(self.local_state))

        super().__init__(
            id=body_id,
            subscribe=subscribe,
            produce=produce,
            state=state,
            fn=self._dispatch_fn,
            label=label,
        )
        # 折叠态只接收发给自己的到时事件，防止其他统一体的 Tick 干扰路由
        if self.folded and self.timers:
            self.filters = {"timer.ticks": {"subject": [body_id]}}

        # 路由记录只存放在实例上，不进入 state，避免污染快照字节
        self._route_lock = threading.Lock()
        self._route_counts: dict[tuple[str, str], int] = {}
        self._route_recent: deque = deque(maxlen=20)

    # ---- 路由 ----
    def _route_timer(self, event) -> tuple[str, object] | None:
        """到时事件按 payload.kind 的代理前缀路由给子体。"""
        if event.cat != "Tmr":
            return None
        proxy = (event.payload or {}).get("kind")
        info = self.timer_proxy.get(proxy)
        if info is None:
            return None
        return info["child"], event

    def _route_event(self, event) -> tuple[str, object] | None:
        """按 dispatch 规则顺序匹配：kinds/subjects 省略表示全部。"""
        timer_route = self._route_timer(event)
        if timer_route is not None:
            return timer_route
        for rule in self.dispatch:
            if rule["kinds"] is not None and event.kind not in rule["kinds"]:
                continue
            if rule["subjects"] is not None and event.subject not in rule["subjects"]:
                continue
            return rule["child"], event
        return None

    def _record_route(self, child_id: str, kind: str) -> None:
        """记录一次父→子路由（计数 + 最近 20 条）。"""
        with self._route_lock:
            key = (child_id, kind)
            self._route_counts[key] = self._route_counts.get(key, 0) + 1
            self._route_recent.append(
                {"parent": self.id, "child": child_id, "kind": kind}
            )

    def routes(self) -> list[dict]:
        """父体路由汇总：parent/child/kind/count。"""
        with self._route_lock:
            return [
                {"parent": self.id, "child": child, "kind": kind, "count": count}
                for (child, kind), count in sorted(self._route_counts.items())
            ]

    def recent_routes(self) -> list[dict]:
        """最近 20 条路由记录。"""
        with self._route_lock:
            return [dict(item) for item in self._route_recent]

    def stats(self) -> dict:
        """复合体只读摘要：路由计数与各子体当前状态（取自父体 state.children）。"""
        children_state = self.state.get("children") or {}
        children = {}
        for child_id in self.child_ids:
            value = children_state.get(child_id)
            children[child_id] = copy.deepcopy(value) if isinstance(value, dict) else None
        return {
            "routed": int(self.state.get("routed", 0)),
            "unmatched": int(self.state.get("unmatched", 0)),
            "children": children,
        }

    # ---- 统一体函数 ----
    def _dispatch_fn(self, state, events):
        """复制 state，逐事件递归调用子体并聚合产出。"""
        new_state = copy.deepcopy(state)
        children_state = new_state.setdefault("children", {})
        routed = 0
        unmatched = 0
        out = []
        for event in events:
            route = self._route_event(event)
            if route is None:
                unmatched += 1
                continue
            child_id, child_event = route
            child = self.child_table[child_id]
            child_state = children_state.get(child_id)
            if child_state is None:
                child_state = copy.deepcopy(child.state)
            child_state, child_out = child.fn(child_state, [child_event])
            children_state[child_id] = child_state
            routed += 1
            out.extend(child_out)
            self._record_route(child_id, event.kind)
        new_state["routed"] = int(new_state.get("routed", 0)) + routed
        new_state["unmatched"] = int(new_state.get("unmatched", 0)) + unmatched
        return new_state, out

    # ---- 快照 ----
    def snapshot_parts(self, state) -> dict[str, bytes]:
        """父自身与每个子体各自一份字节，支持多层递归，互不覆盖。"""
        parts = {self.id: self.serialize(state)}
        children_state = state.get("children", {})
        for child in self.children:
            child_state = children_state.get(child.id, child.state)
            parts.update(child.snapshot_parts(child_state))
        return parts

    # ---- 定时 ----
    def timer_registrations(self) -> list[dict]:
        """定时注册清单；折叠态把子体定时代理到父体名下。"""
        out = []
        for spec in self.timers:
            child_id = str(spec.get("child") or spec.get("body_id") or self.id)
            kind = str(spec["kind"])
            interval = float(spec.get("interval", 1.0))
            end_time = spec.get("end_time")
            if self.folded:
                out.append(
                    {
                        "body_id": self.id,
                        "kind": "%s%s%s" % (child_id, PROXY_SEP, kind),
                        "interval": interval,
                        "end_time": None if end_time is None else float(end_time),
                    }
                )
            else:
                out.append(
                    {
                        "body_id": child_id,
                        "kind": kind,
                        "interval": interval,
                        "end_time": None if end_time is None else float(end_time),
                    }
                )
        return out

    def expanded_children(self) -> list[Body]:
        """展开态可直接注册到引擎的子体列表（子体自带订阅/产出声明）。"""
        return list(self.children)

    # ---- 展示 ----
    def child_view(self, state=None) -> list[dict]:
        """子体展示数据：id/标签/订阅/产出/state 字节。"""
        children_state = (self.state if state is None else state).get("children", {})
        rows = []
        for child in self.children:
            child_state = children_state.get(child.id, child.state)
            rows.append(
                {
                    "id": child.id,
                    "label": child.label,
                    "subscribe": list(child.subscribe),
                    "produce": list(child.produce),
                    "state_bytes": len(child.serialize(child_state)),
                }
            )
        return rows
