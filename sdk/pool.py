"""池角色统一体模板：生命周期状态机写在 state schema 内。

写接口唯一入口是 ``pool.command``（cat 必须 Cmd/Evt）；读接口是四条
``pool.snapshot / pool.delta / pool.sorted / pool.alert``，可被多个下游订阅。
生命周期推进由唯一定时器驱动（expire_tick / alert_tick / sector_check_tick），
业务统一体完全静默时阶段仍按节律推进。所有 state 更新都是纯函数。
"""

from __future__ import annotations

import copy
import threading
from collections import deque

from engine.body import Body
from engine.envelope import new_event
from sdk.lifecycle import (
    PHASE_ADMITTED,
    PHASE_CANDIDATE,
    PHASE_LEAVING,
    PHASE_RESIDENT,
    PHASE_TERMINATED,
    PHASES,
    cycle_transitions,
    validate_lifecycle,
)

# 写接口唯一入口与写命令分类
WRITE_STREAM = "pool.command"
WRITE_KIND = "pool.command"
WRITE_CATS = ("Cmd", "Evt")

# 四条读接口
READ_KINDS = ("pool.snapshot", "pool.delta", "pool.sorted", "pool.alert")
READ_STREAMS = READ_KINDS

# 写操作全集（reside 作为阶段触发词也可由命令显式推进）
WRITE_OPS = ("submit", "admit", "reside", "reject", "expire", "exit", "reset", "update")

# 三个定时注册 kind
TICK_EXPIRE = "expire_tick"
TICK_ALERT = "alert_tick"
TICK_SECTOR = "sector_check_tick"
TICK_KINDS = (TICK_EXPIRE, TICK_ALERT, TICK_SECTOR)

# 幂等键保留上限
APPLIED_LIMIT = 64

DEFAULT_SEGMENTS = ("hot", "warm", "cold")
FLOAT_EPS = 1e-9


def new_pool_state(
    capacity=8,
    phases=None,
    segments=None,
    schema_name="pool.v1",
):
    """构造池 state：schema / 版本 / 容量 / 阶段 / 分段 / 实体 / 统计全部写在 state 内。"""
    phases = list(PHASES if phases is None else phases)
    segments = list(DEFAULT_SEGMENTS if segments is None else segments)
    return {
        "schema": str(schema_name),
        "version": 0,
        "capacity": int(capacity),
        "phases": phases,
        "segments": segments,
        "entities": {},
        "stage_counts": {phase: 0 for phase in phases},
        "throughput": {
            "submitted": 0,
            "admitted": 0,
            "rejected": 0,
            "expired": 0,
            "terminated": 0,
        },
        "applied_keys": [],
        "last_ts": 0.0,
    }


def _copy(state) -> dict:
    """深拷贝 state，保证统一体函数返回新 state。"""
    return copy.deepcopy(state)


def _refresh_counts(state: dict) -> dict:
    """按实体当前阶段重算阶段分布（确定性）。"""
    counts = {phase: 0 for phase in state["phases"]}
    for row in state["entities"].values():
        phase = row.get("phase")
        if phase in counts:
            counts[phase] += 1
    state["stage_counts"] = counts
    return state


def _meta_value(event, key):
    """从信封 meta 取字段，兼容 payload.meta 内嵌写法。"""
    meta = event.meta or {}
    if key in meta:
        return meta.get(key)
    inner = (event.payload or {}).get("meta")
    if isinstance(inner, dict):
        return inner.get(key)
    return None


def _due(now, since, span) -> bool:
    """时间差比较，容忍浮点累加误差。"""
    return float(now) - float(since) >= float(span) - FLOAT_EPS


class PoolBody(Body):
    """池角色统一体：F 类容器的统一模板。"""

    def __init__(
        self,
        body_id,
        capacity=8,
        expire_seconds=6.0,
        leave_grace=2.0,
        admit_grace=1.2,
        reside_grace=1.2,
        alert_threshold=2,
        segments=DEFAULT_SEGMENTS,
        expire_interval=2.0,
        alert_interval=3.0,
        sector_interval=5.0,
        schema_name="pool.v1",
        phases=None,
        label="",
        subscribe=None,
        produce=None,
        chain_from_delta=False,
        chain_stream="pool.delta",
        allow_reenter=False,
    ):
        phases = tuple(PHASES if phases is None else phases)
        if len(phases) != 5:
            raise ValueError("池阶段必须是五元组: %r" % (phases,))
        segments = tuple(segments or ())
        if not segments:
            raise ValueError("池分段不得为空: %s" % body_id)
        capacity = int(capacity)
        if capacity <= 0:
            raise ValueError("池容量必须为正: %s" % body_id)
        if float(expire_seconds) <= 0:
            raise ValueError("池到期时长必须为正: %s" % body_id)

        self.capacity = capacity
        self.expire_seconds = float(expire_seconds)
        self.leave_grace = float(leave_grace)
        self.admit_grace = float(admit_grace)
        self.reside_grace = float(reside_grace)
        self.alert_threshold = int(alert_threshold)
        self.segments = segments
        self.expire_interval = float(expire_interval)
        self.alert_interval = float(alert_interval)
        self.sector_interval = float(sector_interval)
        self.schema_name = str(schema_name)
        self.phases = phases
        self.chain_from_delta = bool(chain_from_delta)
        self.chain_stream = str(chain_stream)
        if not self.chain_stream:
            raise ValueError("chain_stream 不得为空: %s" % body_id)
        self.allow_reenter = bool(allow_reenter)
        self.transitions = cycle_transitions(phases)
        validate_lifecycle(phases, self.transitions)

        sub = list(subscribe) if subscribe is not None else [WRITE_STREAM, "timer.ticks"]
        prod = list(produce) if produce is not None else list(READ_STREAMS)
        if self.chain_from_delta and self.chain_stream not in sub:
            sub.append(self.chain_stream)

        # 路由记录与告警只存放实例上，不进入 state（避免污染快照字节）
        self._lock = threading.Lock()
        self._transitions: deque = deque(maxlen=20)
        self._alerts: deque = deque(maxlen=20)

        super().__init__(
            id=body_id,
            subscribe=sub,
            produce=prod,
            state=new_pool_state(
                capacity=capacity,
                phases=phases,
                segments=segments,
                schema_name=schema_name,
            ),
            fn=self._run,
            label=label,
            filters={"timer.ticks": {"subject": [str(body_id)]}},
        )
        self.out_kinds = list(READ_KINDS)

    # ---- 统一体函数 ----
    def _run(self, state, events):
        """逐事件处理：Tmr 推进生命周期，Cmd 走写接口，chain 时吸收外部 Resident delta。"""
        new_state = _copy(state)
        out = []
        for event in events:
            ts = float(event.ts)
            now = ts if ts > 0.0 else float(new_state.get("last_ts", 0.0))
            if event.cat == "Tmr":
                self._on_timer(new_state, event, out, now)
            elif event.kind == WRITE_KIND and event.cat in WRITE_CATS:
                self._on_command(new_state, event, out, now)
            elif self.chain_from_delta and event.kind == "pool.delta":
                # 链吸收按 kind 分派而非流名：链流（默认 pool.delta，或经
                # 延迟体转发的 pool.delta.delay）schema 恒为 pool.delta，
                # 延迟/转发统一体保留原 kind，路由按 kind∈schema 归流。
                self._on_chain(new_state, event, out, now)
            if ts > 0.0:
                new_state["last_ts"] = ts
        return new_state, out

    # ---- 写接口 ----
    def _on_command(self, state, event, out, now) -> None:
        """唯一写入口：幂等键 → 期望版本 → 按 op 应用。"""
        payload = event.payload or {}
        key = _meta_value(event, "idempotency_key")
        if key is not None and str(key) in state["applied_keys"]:
            return
        expected = _meta_value(event, "expected_version")
        if expected is not None:
            try:
                expected_int = int(expected)
            except (TypeError, ValueError):
                expected_int = None
            if expected_int is not None and expected_int != int(state["version"]):
                self._alert(
                    out,
                    event.subject,
                    "stale_version",
                    "期望版本 %d，当前版本 %d" % (expected_int, int(state["version"])),
                    now,
                )
                return
        op = payload.get("op")
        entity_id = str(payload.get("id") or event.subject)
        if op not in WRITE_OPS:
            self._alert(out, entity_id, "invalid_transition", "未知写操作: %r" % (op,), now)
            return
        handler = {
            "submit": self._op_submit,
            "admit": self._op_admit,
            "reside": self._op_reside,
            "reject": self._op_reject,
            "expire": self._op_expire,
            "exit": self._op_exit,
            "reset": self._op_reset,
            "update": self._op_update,
        }[op]
        handled = handler(state, entity_id, payload, out, now)
        if handled and key is not None:
            state["applied_keys"].append(str(key))
            if len(state["applied_keys"]) > APPLIED_LIMIT:
                state["applied_keys"] = state["applied_keys"][-APPLIED_LIMIT:]

    def _op_submit(self, state, entity_id, payload, out, now) -> bool:
        """创建 Candidate；容量已满则拒收并产 capacity 告警。"""
        entities = state["entities"]
        if entity_id in entities:
            row = entities[entity_id]
            if self.allow_reenter and row["phase"] == PHASE_TERMINATED:
                # 终止后再次提交 = 新一轮生命周期（重置为 Candidate，允许重新入池）
                score = float(payload.get("score", 0.0) or 0.0)
                row["phase"] = state["phases"][0]
                row["score"] = score
                row["segment"] = self._segment_for(score)
                row["entered_ts"] = float(now)
                row["stage_ts"] = float(now)
                row["updated_ts"] = float(now)
                row["record"] = copy.deepcopy(payload.get("record") or {})
                state["throughput"]["submitted"] = int(state["throughput"]["submitted"]) + 1
                state["version"] = int(state["version"]) + 1
                _refresh_counts(state)
                self._emit_delta(out, entity_id, row, now)
                self._record_transition("", row["phase"], "submit", entity_id, now)
                return True
            # 重复 submit 视为同一标的的字段刷新（不重复占用容量、不计拒收）
            if "score" in payload:
                row["score"] = float(payload.get("score", row["score"]) or 0.0)
                row["segment"] = self._segment_for(row["score"])
            if isinstance(payload.get("record"), dict):
                row["record"] = copy.deepcopy(payload["record"])
            row["updated_ts"] = float(now)
            state["version"] = int(state["version"]) + 1
            _refresh_counts(state)
            self._emit_delta(out, entity_id, row, now)
            self._record_transition(row["phase"], row["phase"], "update", entity_id, now)
            return True
        if len(entities) >= int(state["capacity"]):
            state["throughput"]["rejected"] = int(state["throughput"]["rejected"]) + 1
            self._alert(
                out,
                self.id,
                "capacity",
                "容量已满（%d/%d），拒收 %s" % (len(entities), int(state["capacity"]), entity_id),
                now,
            )
            return True
        score = float(payload.get("score", 0.0) or 0.0)
        row = {
            "phase": state["phases"][0],
            "score": score,
            "segment": self._segment_for(score),
            "entered_ts": float(now),
            "stage_ts": float(now),
            "updated_ts": float(now),
            "record": copy.deepcopy(payload.get("record") or {}),
        }
        entities[entity_id] = row
        state["throughput"]["submitted"] = int(state["throughput"]["submitted"]) + 1
        state["version"] = int(state["version"]) + 1
        _refresh_counts(state)
        self._emit_delta(out, entity_id, row, now)
        self._record_transition("", row["phase"], "submit", entity_id, now)
        return True

    def _op_admit(self, state, entity_id, payload, out, now) -> bool:
        return self._apply(state, entity_id, "admit", out, now)

    def _op_reside(self, state, entity_id, payload, out, now) -> bool:
        return self._apply(state, entity_id, "reside", out, now)

    def _op_reject(self, state, entity_id, payload, out, now) -> bool:
        return self._apply(state, entity_id, "reject", out, now)

    def _op_expire(self, state, entity_id, payload, out, now) -> bool:
        return self._apply(state, entity_id, "expire", out, now)

    def _op_exit(self, state, entity_id, payload, out, now) -> bool:
        return self._apply(state, entity_id, "exit", out, now)

    def _op_reset(self, state, entity_id, payload, out, now) -> bool:
        return self._apply(state, entity_id, "reset", out, now)

    def _op_update(self, state, entity_id, payload, out, now) -> bool:
        """字段更新：Resident 自环（sector_change/alert），其余阶段仅更新字段。"""
        entities = state["entities"]
        row = entities.get(entity_id)
        if row is None:
            self._alert(out, entity_id, "invalid_transition", "实体不存在", now)
            return False
        if "score" in payload:
            row["score"] = float(payload.get("score", row["score"]) or 0.0)
        if "record" in payload and isinstance(payload.get("record"), dict):
            row["record"] = copy.deepcopy(payload["record"])
        if "segment" in payload and payload.get("segment") in self.segments:
            row["segment"] = str(payload["segment"])
        elif row["phase"] == PHASE_RESIDENT:
            row["segment"] = self._segment_for(row["score"])
        row["updated_ts"] = float(now)
        if row["phase"] == PHASE_RESIDENT:
            row["stage_ts"] = float(now)
        state["version"] = int(state["version"]) + 1
        _refresh_counts(state)
        self._emit_delta(out, entity_id, row, now)
        trigger = "sector_change" if row["phase"] == PHASE_RESIDENT else "update"
        self._record_transition(row["phase"], row["phase"], trigger, entity_id, now)
        return True

    def _apply(self, state, entity_id, trigger, out, now) -> bool:
        """按生命周期表推进；非法转换只产告警，不修改状态。"""
        row = state["entities"].get(entity_id)
        if row is None:
            self._alert(out, entity_id, "invalid_transition", "实体不存在", now)
            return False
        key = (row["phase"], trigger)
        target = self.transitions.get(key)
        if target is None:
            self._alert(
                out,
                entity_id,
                "invalid_transition",
                "非法转换 %s --%s-->" % (row["phase"], trigger),
                now,
            )
            return False
        row["phase"] = target
        row["stage_ts"] = float(now)
        row["updated_ts"] = float(now)
        self._bump_throughput(state, target)
        state["version"] = int(state["version"]) + 1
        _refresh_counts(state)
        self._emit_delta(out, entity_id, row, now)
        self._record_transition(key[0], target, trigger, entity_id, now)
        return True

    @staticmethod
    def _bump_throughput(state, target_phase) -> None:
        """按目标阶段累计吞吐：Admitted / Leaving / Terminated。"""
        throughput = state["throughput"]
        if target_phase == PHASE_ADMITTED:
            throughput["admitted"] = int(throughput["admitted"]) + 1
        elif target_phase == PHASE_LEAVING:
            throughput["expired"] = int(throughput["expired"]) + 1
        elif target_phase == PHASE_TERMINATED:
            throughput["terminated"] = int(throughput["terminated"]) + 1

    # ---- chain 模式 ----
    def _on_chain(self, state, event, out, now) -> None:
        """吸收外部 Resident delta 入池；跳过自产事件，避免自激。"""
        meta = event.meta or {}
        if str(meta.get("body") or "") == self.id:
            return
        payload = event.payload or {}
        if payload.get("op") != "put":
            return
        record = payload.get("record") or {}
        if record.get("phase") != PHASE_RESIDENT:
            return
        record = copy.deepcopy(record)
        if payload.get("price") not in (None, ""):
            try:
                record.setdefault("price", float(payload.get("price")))
            except (TypeError, ValueError):
                pass
        entity_id = str(payload.get("id") or event.subject)
        score = float(record.get("score", 0.0) or 0.0)
        entities = state["entities"]
        row = entities.get(entity_id)
        if row is None:
            if len(entities) >= int(state["capacity"]):
                state["throughput"]["rejected"] = int(state["throughput"]["rejected"]) + 1
                self._alert(out, self.id, "capacity", "容量已满，拒收 %s" % entity_id, now)
                return
            entities[entity_id] = {
                "phase": PHASE_RESIDENT,
                "score": score,
                "segment": self._segment_for(score),
                "entered_ts": float(now),
                "stage_ts": float(now),
                "updated_ts": float(now),
                "record": copy.deepcopy(record),
            }
            state["throughput"]["submitted"] = int(state["throughput"]["submitted"]) + 1
            state["throughput"]["admitted"] = int(state["throughput"]["admitted"]) + 1
            self._record_transition("", PHASE_RESIDENT, "chain", entity_id, now)
        else:
            row["score"] = score
            row["segment"] = self._segment_for(score)
            row["record"] = copy.deepcopy(record)
            row["updated_ts"] = float(now)
        state["version"] = int(state["version"]) + 1
        _refresh_counts(state)
        # 链式入池立即产出一条 delta，供下游权重/可视化及时观察
        self._emit_delta(out, entity_id, entities[entity_id], now)

    def _on_timer(self, state, event, out, now) -> None:
        kind = (event.payload or {}).get("kind")
        if kind == TICK_EXPIRE:
            self._on_expire(state, out, now)
        elif kind == TICK_ALERT:
            self._on_alert(state, out, now)
        elif kind == TICK_SECTOR:
            self._on_sector(state, out, now)

    def _on_expire(self, state, out, now) -> None:
        """按 id 排序逐实体推进一格阶段，然后各产一条 snapshot 与 sorted。"""
        entities = state["entities"]
        for entity_id in sorted(entities):
            row = entities[entity_id]
            phase = row["phase"]
            if phase == PHASE_CANDIDATE:
                if _due(now, row["stage_ts"], self.admit_grace):
                    self._apply(state, entity_id, "admit", out, now)
            elif phase == PHASE_ADMITTED:
                if _due(now, row["stage_ts"], self.reside_grace):
                    self._apply(state, entity_id, "reside", out, now)
            elif phase == PHASE_RESIDENT:
                if _due(now, row["entered_ts"], self.expire_seconds):
                    self._apply(state, entity_id, "expire", out, now)
            elif phase == PHASE_LEAVING:
                if _due(now, row["stage_ts"], self.leave_grace):
                    self._apply(state, entity_id, "exit", out, now)
        out.append(self._snapshot_event(state, now))
        out.append(self._sorted_event(state, now))

    def _on_alert(self, state, out, now) -> None:
        """低分告警逐实体产出；容量使用率≥0.9 每 tick 至多一条。"""
        for entity_id in sorted(state["entities"]):
            row = state["entities"][entity_id]
            if row["phase"] == PHASE_RESIDENT and row["score"] < self.alert_threshold:
                self._alert(out, entity_id, "low_score", "分数 %.4f 低于阈值 %d" % (
                    row["score"], self.alert_threshold
                ), now)
        fill = self._fill(state)
        if fill >= 0.9:
            self._alert(out, self.id, "near_capacity", "容量使用率 %.4f" % fill, now)

    def _on_sector(self, state, out, now) -> None:
        """按分数重算分段；变化才更新并产 delta。"""
        for entity_id in sorted(state["entities"]):
            row = state["entities"][entity_id]
            segment = self._segment_for(row["score"])
            if segment == row["segment"]:
                continue
            row["segment"] = segment
            row["updated_ts"] = float(now)
            state["version"] = int(state["version"]) + 1
            _refresh_counts(state)
            self._emit_delta(out, entity_id, row, now)
            self._record_transition(row["phase"], row["phase"], "sector_change", entity_id, now)

    # ---- 事件产出 ----
    def _emit_delta(self, out, entity_id, row, now) -> None:
        out.append(
            new_event(
                "Evt",
                "pool.delta",
                entity_id,
                {
                    "op": "put",
                    "id": entity_id,
                    "record": {
                        "phase": row["phase"],
                        "score": row["score"],
                        "segment": row["segment"],
                        "entered_ts": row["entered_ts"],
                        "updated_ts": row["updated_ts"],
                    },
                    "price": float((row.get("record") or {}).get("price") or 0.0),
                },
                {"body": self.id, "phase": row["phase"]},
                ts=float(now),
            )
        )

    def _alert(self, out, subject, reason, detail, now) -> None:
        """产出一条 pool.alert，并记入实例环形缓冲。"""
        out.append(
            new_event(
                "Evt",
                "pool.alert",
                str(subject),
                {"reason": str(reason), "id": str(subject), "detail": str(detail)},
                {"body": self.id},
                ts=float(now),
            )
        )
        with self._lock:
            self._alerts.append(
                {"ts": float(now), "id": str(subject), "reason": str(reason)}
            )

    def _record_transition(self, from_phase, to_phase, trigger, entity_id, now) -> None:
        with self._lock:
            self._transitions.append(
                {
                    "ts": float(now),
                    "id": str(entity_id),
                    "from": str(from_phase),
                    "to": str(to_phase),
                    "trigger": str(trigger),
                }
            )

    def _snapshot_event(self, state, now):
        entities = state["entities"]
        rows = [
            {
                "id": entity_id,
                "phase": entities[entity_id]["phase"],
                "score": entities[entity_id]["score"],
                "segment": entities[entity_id]["segment"],
                "entered_ts": entities[entity_id]["entered_ts"],
                "updated_ts": entities[entity_id]["updated_ts"],
            }
            for entity_id in sorted(entities)
        ]
        payload = {
            "capacity": int(state["capacity"]),
            "count": len(entities),
            "fill": self._fill(state),
            "version": int(state["version"]),
            "stage_counts": dict(state["stage_counts"]),
            "entities": rows,
        }
        return new_event("Evt", "pool.snapshot", self.id, payload, {"body": self.id}, ts=float(now))

    def _sorted_event(self, state, now):
        entities = state["entities"]
        ids = sorted(entities, key=lambda entity_id: (-entities[entity_id]["score"], entity_id))
        payload = {
            "ids": ids,
            "scores": {entity_id: entities[entity_id]["score"] for entity_id in ids},
            "order": "desc",
        }
        return new_event("Evt", "pool.sorted", self.id, payload, {"body": self.id}, ts=float(now))

    # ---- 小工具 ----
    def _fill(self, state) -> float:
        capacity = int(state["capacity"])
        return round(len(state["entities"]) / capacity, 4) if capacity > 0 else 0.0

    def _segment_for(self, score) -> str:
        high = self.alert_threshold + 2
        low = self.alert_threshold - 1
        score = float(score)
        if score >= high:
            return self.segments[0]
        if score <= low:
            return self.segments[-1]
        return self.segments[1] if len(self.segments) > 1 else self.segments[0]

    # ---- 定时注册 ----
    def timer_registrations(self) -> list[dict]:
        """三条定时注册：到期推进、告警巡检、分段重算；end_time None 表示无限。"""
        return [
            {
                "body_id": self.id,
                "kind": TICK_EXPIRE,
                "interval": self.expire_interval,
                "end_time": None,
            },
            {
                "body_id": self.id,
                "kind": TICK_ALERT,
                "interval": self.alert_interval,
                "end_time": None,
            },
            {
                "body_id": self.id,
                "kind": TICK_SECTOR,
                "interval": self.sector_interval,
                "end_time": None,
            },
        ]

    # ---- 只读接口 ----
    def pool_summary(self) -> dict:
        """池摘要：版本、实体数、容量、填充度、阶段分布、实体行、吞吐与记录计数。"""
        state = self.state or {}
        entities = state.get("entities") or {}
        rows = [
            {
                "id": entity_id,
                "phase": entities[entity_id]["phase"],
                "score": entities[entity_id]["score"],
                "segment": entities[entity_id]["segment"],
                "entered_ts": entities[entity_id]["entered_ts"],
                "updated_ts": entities[entity_id]["updated_ts"],
            }
            for entity_id in sorted(entities)
        ]
        with self._lock:
            alerts = len(self._alerts)
            transitions = len(self._transitions)
        return {
            "version": int(state.get("version", 0)),
            "count": len(entities),
            "capacity": int(state.get("capacity", self.capacity)),
            "fill": self._fill(state),
            "stage_counts": dict(state.get("stage_counts") or {}),
            "entities": rows,
            "throughput": dict(state.get("throughput") or {}),
            "applied": len(state.get("applied_keys") or []),
            "alerts": alerts,
            "transitions": transitions,
            "phases": list(state.get("phases") or self.phases),
        }

    def recent_alerts(self) -> list[dict]:
        """最近 20 条告警（ts/id/reason）。"""
        with self._lock:
            return [dict(item) for item in self._alerts]

    def recent_transitions(self) -> list[dict]:
        """最近 20 条生命周期转换（ts/id/from/to/trigger）。"""
        with self._lock:
            return [dict(item) for item in self._transitions]


class PositionBookBody(PoolBody):
    """F 类容器：持仓簿。阶段为 Flat/Opening/Open/Reducing/Closed。"""

    def __init__(self, body_id="position.book", label="持仓簿", **kwargs):
        phases = kwargs.pop("phases", ("Flat", "Opening", "Open", "Reducing", "Closed"))
        kwargs.setdefault("schema_name", "position_book.v1")
        super().__init__(body_id, phases=phases, label=label, **kwargs)


class OrderBookBody(PoolBody):
    """F 类容器：订单簿。阶段为 Draft/Submitted/Partial/Filled/Cancelled。"""

    def __init__(self, body_id="order.book", label="订单簿", **kwargs):
        phases = kwargs.pop("phases", ("Draft", "Submitted", "Partial", "Filled", "Cancelled"))
        kwargs.setdefault("schema_name", "order_book.v1")
        super().__init__(body_id, phases=phases, label=label, **kwargs)
