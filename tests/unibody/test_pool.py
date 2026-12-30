# -*- coding: utf-8 -*-
"""池（PoolBody）统一体完整测试——B06 portfolio 域（27 项 r_specific）。

r_specific（R-F01-158）：「池生命周期由唯一定时器驱动」
    （R-F02-132）：「池角色是普通统一体，无第二套调度」
    （R-F07-089）：「池生命周期可选，状态机任意」

§1 真实配置：BUSINESS_DSL 节点 pool.candidate（候选池，capacity 5、
    expire_seconds 6.0、alert_threshold 1，subscribe pool.command＋
    timer.ticks）与 pool.resident（停留池，capacity 3、expire_seconds 12.0、
    alert_threshold 2、chain_from_delta True、chain_stream
    "pool.delta.delay"——R1（任务11 工作1）链吸收经 pool.resident.delay1
    延迟体闭环：resident 产 pool.delta→delay1（帧延迟 1）→
    pool.delta.delay→resident 链吸收，直订自环由延迟切断（DS-CYCLE-01））
    （config/business_graph.py）；produce 四读接口
    pool.snapshot/delta/sorted/alert；工厂 _factory_pool（config/graph.py）
    int/float 强转＋ValueError 包装构造 PoolBody（sdk/pool.py L114）；
    T3 先行检查 _check_pool（config/typesystem.py L201）遮蔽 capacity/
    expire_seconds/segments/phases 的多数工厂参数错。

§2 全系统上下文：命令源 signal.threshold（bodies/pool_demo.py，因子值过
    阈值→op submit、幂等键 signal:<symbol>:<factor>:<score>、envelope
    meta 携带）；订阅表 pool.command → [pool.candidate, pool.resident]
    （全量命令、无过滤），pool.delta → [pool.resident.delay1,
    portfolio.weights]（R1 后链吸收走 pool.delta.delay →
    [pool.resident]）；自然命令波按处理帧 {20:8, 22:8, 24:7, 26:8, 28:8, 30:7}，首波 ts 全为
    15.599999999999996（因子事件 ts，非处理帧时钟）。BacktestClock 步长
    1.2 有浮点累积误差（clock(20)=23.999999999999993），Tmr fire 帧即
    处理帧（iteration 内 _tick 先入队 timer.ticks，流注册序 timer.ticks=0
    先于 pool.command=80）；体产命令滞后一帧处理。

§3 功能面：写接口单入口（幂等键→期望版本→8 op 分派→handled 才记键，
    容量拒收记键、缺实体/非法转换不记）；定时驱动四段生命周期
    （admit/reside 宽限、expire 到期、exit 离池、reject/reset/reenter）；
    低分/近容/容量/非法转换告警；分段重算（Resident 刷新即时、非 Resident
    靠 sector 检查）；chain 吸收外部 Resident delta；容量拒收；快照/排序
    只读视图与 state 一致（视图是缓存，池本体在池角色 state）；自定义五
    元组 phases（生命周期可选、状态机任意、定时器对自定义相位惰性）；池
    角色模板 PositionBookBody/OrderBookBody；T3＋工厂配置反例；静默强转
    记录；复跑等价。

第二源纪律：期望值由独立第二源重算——测试内 _PoolReplay 状态机（与
    sdk/pool.py 同语义的独立实现，探针 b06_probe8 已对 30 帧默认图对账
    state/transitions/alerts/发射事件流 0 diff）重放 trace 重建输入
    （processed 记录按（处理帧, 流注册序, seq）排序），与真实体逐位对账；
    自然锚（f30 version 62/56、生命周期 ts、命令波、吞吐计数）均来自
    探针校准，不读被测体内部实现取值。
"""

import copy
import json
from collections import deque

import pytest

from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError
from conftest import dsl_variant, replay_digest
from engine.envelope import new_event
from engine.timer import ENDLESS
from sdk.pool import (
    READ_KINDS,
    WRITE_KIND,
    WRITE_OPS,
    WRITE_STREAM,
    OrderBookBody,
    PoolBody,
    PositionBookBody,
)

CANDIDATE_ID = "pool.candidate"
RESIDENT_ID = "pool.resident"
SYMBOLS = ("000001.SZ", "000858.SZ", "600000.SH", "600519.SH")
FIX_T3 = "池容量必须为正整数、到期时长为正、segments 非空、phases 为五元组"
BIG_GRACES = {"admit_grace": 100.0, "reside_grace": 100.0,
              "expire_seconds": 100.0, "leave_grace": 100.0}
WAVES = {20: 8, 22: 8, 24: 7, 26: 8, 28: 8, 30: 7}
TS_SUBMIT = 15.599999999999996
TS_ADMIT = 25.199999999999992
TS_RESIDE = 26.39999999999999
TS_EXPIRE = 28.79999999999999
TS_EXIT = 31.19999999999999

PHASES = ("Candidate", "Admitted", "Resident", "Leaving", "Terminated")
_EPS = 1e-9
_STREAM_IDX = {"timer.ticks": 0, "pool.command": 1, "pool.delta": 2}
# 池体产出流集合（自产事件归属面）。R1（任务11 工作1）后
# pool.resident.delay1 在 pool.delta.delay 流上透传延迟副本：副本
# kind 与 meta.body 均保留原生产者（engine/core.py submit 首记
# record.stream＝push 流），按 meta.body 归属须叠加产出流过滤
# （先例 test_risk_drawdown._update_records 按 stream 精确过滤）。
_POOL_PRODUCE = ("pool.snapshot", "pool.delta", "pool.sorted", "pool.alert")

EXPECTED_TRANSITIONS = {
    ("Candidate", "admit"): "Admitted",
    ("Candidate", "reject"): "Terminated",
    ("Admitted", "reside"): "Resident",
    ("Resident", "expire"): "Leaving",
    ("Resident", "alert"): "Resident",
    ("Resident", "sector_change"): "Resident",
    ("Leaving", "exit"): "Terminated",
    ("Terminated", "reset"): "Candidate",
}


def _due(now, since, span):
    return float(now) - float(since) >= float(span) - _EPS


class _PoolReplay:
    """独立第二源：池状态机重实现（与 sdk/pool.py 同语义、独立实现）。

    探针 b06_probe8 已用 30 帧默认图与真实体对账 0 diff 后原样移植。
    """

    def __init__(self, pool_id, capacity, expire_seconds, leave_grace,
                 admit_grace, reside_grace, alert_threshold,
                 chain_from_delta=False, allow_reenter=False):
        self.id = pool_id
        self.capacity = int(capacity)
        self.expire_seconds = float(expire_seconds)
        self.leave_grace = float(leave_grace)
        self.admit_grace = float(admit_grace)
        self.reside_grace = float(reside_grace)
        self.alert_threshold = int(alert_threshold)
        self.segments = ("hot", "warm", "cold")
        self.chain_from_delta = bool(chain_from_delta)
        self.allow_reenter = bool(allow_reenter)
        self.state = {
            "version": 0, "entities": {}, "stage_counts": {p: 0 for p in PHASES},
            "throughput": {"submitted": 0, "admitted": 0, "rejected": 0,
                           "expired": 0, "terminated": 0},
            "applied_keys": [], "last_ts": 0.0,
        }
        self.transitions = deque(maxlen=20)
        self.alerts = deque(maxlen=20)
        self.emitted = []

    # ---- 工具 ----
    def _fill(self):
        return round(len(self.state["entities"]) / self.capacity, 4)

    def _segment_for(self, score):
        score = float(score)
        if score >= self.alert_threshold + 2:
            return self.segments[0]
        if score <= self.alert_threshold - 1:
            return self.segments[-1]
        return self.segments[1]

    def _refresh_counts(self):
        counts = {p: 0 for p in PHASES}
        for row in self.state["entities"].values():
            if row["phase"] in counts:
                counts[row["phase"]] += 1
        self.state["stage_counts"] = counts

    def _record_transition(self, from_phase, to_phase, trigger, entity_id, now):
        self.transitions.append({"ts": float(now), "id": str(entity_id),
                                 "from": str(from_phase), "to": str(to_phase),
                                 "trigger": str(trigger)})

    def _emit(self, kind, subject, payload, now):
        self.emitted.append({"kind": kind, "subject": str(subject),
                             "ts": float(now), "payload": payload})

    def _emit_delta(self, entity_id, row, now):
        self._emit("pool.delta", entity_id, {
            "op": "put", "id": entity_id,
            "record": {"phase": row["phase"], "score": row["score"],
                       "segment": row["segment"],
                       "entered_ts": row["entered_ts"],
                       "updated_ts": row["updated_ts"]},
            "price": float((row.get("record") or {}).get("price") or 0.0),
        }, now)

    def _alert(self, subject, reason, detail, now):
        self._emit("pool.alert", str(subject),
                   {"reason": str(reason), "id": str(subject),
                    "detail": str(detail)}, now)
        self.alerts.append({"ts": float(now), "id": str(subject),
                            "reason": str(reason)})

    def _apply(self, entity_id, trigger, now):
        row = self.state["entities"].get(entity_id)
        if row is None:
            self._alert(entity_id, "invalid_transition", "实体不存在", now)
            return False
        key = (row["phase"], trigger)
        target = EXPECTED_TRANSITIONS.get(key)
        if target is None:
            self._alert(entity_id, "invalid_transition",
                        "非法转换 %s --%s-->" % (row["phase"], trigger), now)
            return False
        row["phase"] = target
        row["stage_ts"] = float(now)
        row["updated_ts"] = float(now)
        tp = self.state["throughput"]
        if target == "Admitted":
            tp["admitted"] += 1
        elif target == "Leaving":
            tp["expired"] += 1
        elif target == "Terminated":
            tp["terminated"] += 1
        self.state["version"] += 1
        self._refresh_counts()
        self._emit_delta(entity_id, row, now)
        self._record_transition(key[0], target, trigger, entity_id, now)
        return True

    # ---- 输入处理 ----
    def feed(self, cat, kind, subject, ts, payload, meta):
        now = float(ts)
        if kind == "timer.tick":
            tick = (payload or {}).get("kind")
            if tick == "expire_tick":
                self._on_expire(now)
            elif tick == "alert_tick":
                self._on_alert(now)
            elif tick == "sector_check_tick":
                self._on_sector(now)
            return
        if kind == "pool.command" and cat in ("Cmd", "Evt"):
            self._on_command(subject, payload, meta, now)
            return
        if self.chain_from_delta and kind == "pool.delta":
            self._on_chain(subject, payload, meta, now)

    def _on_expire(self, now):
        for entity_id in sorted(self.state["entities"]):
            row = self.state["entities"][entity_id]
            phase = row["phase"]
            if phase == "Candidate":
                if _due(now, row["stage_ts"], self.admit_grace):
                    self._apply(entity_id, "admit", now)
            elif phase == "Admitted":
                if _due(now, row["stage_ts"], self.reside_grace):
                    self._apply(entity_id, "reside", now)
            elif phase == "Resident":
                if _due(now, row["entered_ts"], self.expire_seconds):
                    self._apply(entity_id, "expire", now)
            elif phase == "Leaving":
                if _due(now, row["stage_ts"], self.leave_grace):
                    self._apply(entity_id, "exit", now)
        ents = self.state["entities"]
        self._emit("pool.snapshot", self.id, {
            "capacity": self.capacity, "count": len(ents), "fill": self._fill(),
            "version": self.state["version"],
            "stage_counts": dict(self.state["stage_counts"]),
            "entities": [
                {"id": eid, "phase": ents[eid]["phase"], "score": ents[eid]["score"],
                 "segment": ents[eid]["segment"],
                 "entered_ts": ents[eid]["entered_ts"],
                 "updated_ts": ents[eid]["updated_ts"]}
                for eid in sorted(ents)
            ],
        }, now)
        ids = sorted(ents, key=lambda eid: (-ents[eid]["score"], eid))
        self._emit("pool.sorted", self.id, {
            "ids": ids,
            "scores": {eid: ents[eid]["score"] for eid in ids},
            "order": "desc",
        }, now)

    def _on_alert(self, now):
        for entity_id in sorted(self.state["entities"]):
            row = self.state["entities"][entity_id]
            if row["phase"] == "Resident" and row["score"] < self.alert_threshold:
                self._alert(entity_id, "low_score",
                            "分数 %.4f 低于阈值 %d" % (row["score"], self.alert_threshold), now)
        if self._fill() >= 0.9:
            self._alert(self.id, "near_capacity", "容量使用率 %.4f" % self._fill(), now)

    def _on_sector(self, now):
        for entity_id in sorted(self.state["entities"]):
            row = self.state["entities"][entity_id]
            segment = self._segment_for(row["score"])
            if segment == row["segment"]:
                continue
            row["segment"] = segment
            row["updated_ts"] = float(now)
            self.state["version"] += 1
            self._refresh_counts()
            self._emit_delta(entity_id, row, now)
            self._record_transition(row["phase"], row["phase"], "sector_change",
                                    entity_id, now)

    def _on_command(self, subject, payload, meta, now):
        payload = payload or {}
        meta = meta or {}
        key = meta.get("idempotency_key",
                       (payload.get("meta") or {}).get("idempotency_key")
                       if isinstance(payload.get("meta"), dict) else None)
        if key is not None and str(key) in self.state["applied_keys"]:
            return
        expected = meta.get("expected_version",
                            (payload.get("meta") or {}).get("expected_version")
                            if isinstance(payload.get("meta"), dict) else None)
        if expected is not None:
            try:
                expected_int = int(expected)
            except (TypeError, ValueError):
                expected_int = None
            if expected_int is not None and expected_int != int(self.state["version"]):
                self._alert(subject, "stale_version",
                            "期望版本 %d，当前版本 %d" % (
                                expected_int, int(self.state["version"])), now)
                return
        op = payload.get("op")
        entity_id = str(payload.get("id") or subject)
        if op not in ("submit", "admit", "reside", "reject", "expire",
                      "exit", "reset", "update"):
            self._alert(entity_id, "invalid_transition", "未知写操作: %r" % (op,), now)
            return
        if op == "submit":
            handled = self._op_submit(entity_id, payload, now)
        elif op == "update":
            handled = self._op_update(entity_id, payload, now)
        else:
            handled = self._apply(entity_id, op, now)
        if handled and key is not None:
            self.state["applied_keys"].append(str(key))
            if len(self.state["applied_keys"]) > 64:
                self.state["applied_keys"] = self.state["applied_keys"][-64:]

    def _op_submit(self, entity_id, payload, now):
        entities = self.state["entities"]
        if entity_id in entities:
            row = entities[entity_id]
            if self.allow_reenter and row["phase"] == "Terminated":
                score = float(payload.get("score", 0.0) or 0.0)
                row.update({
                    "phase": "Candidate", "score": score,
                    "segment": self._segment_for(score),
                    "entered_ts": float(now), "stage_ts": float(now),
                    "updated_ts": float(now),
                    "record": copy.deepcopy(payload.get("record") or {}),
                })
                self.state["throughput"]["submitted"] += 1
                self.state["version"] += 1
                self._refresh_counts()
                self._emit_delta(entity_id, row, now)
                self._record_transition("", "Candidate", "submit", entity_id, now)
                return True
            if "score" in payload:
                row["score"] = float(payload.get("score", row["score"]) or 0.0)
                row["segment"] = self._segment_for(row["score"])
            if isinstance(payload.get("record"), dict):
                row["record"] = copy.deepcopy(payload["record"])
            row["updated_ts"] = float(now)
            self.state["version"] += 1
            self._refresh_counts()
            self._emit_delta(entity_id, row, now)
            self._record_transition(row["phase"], row["phase"], "update",
                                    entity_id, now)
            return True
        if len(entities) >= self.capacity:
            self.state["throughput"]["rejected"] += 1
            self._alert(self.id, "capacity",
                        "容量已满（%d/%d），拒收 %s" % (
                            len(entities), self.capacity, entity_id), now)
            return True
        score = float(payload.get("score", 0.0) or 0.0)
        entities[entity_id] = {
            "phase": "Candidate", "score": score,
            "segment": self._segment_for(score),
            "entered_ts": float(now), "stage_ts": float(now),
            "updated_ts": float(now),
            "record": copy.deepcopy(payload.get("record") or {}),
        }
        self.state["throughput"]["submitted"] += 1
        self.state["version"] += 1
        self._refresh_counts()
        self._emit_delta(entity_id, entities[entity_id], now)
        self._record_transition("", "Candidate", "submit", entity_id, now)
        return True

    def _op_update(self, entity_id, payload, now):
        row = self.state["entities"].get(entity_id)
        if row is None:
            self._alert(entity_id, "invalid_transition", "实体不存在", now)
            return False
        if "score" in payload:
            row["score"] = float(payload.get("score", row["score"]) or 0.0)
        if "record" in payload and isinstance(payload.get("record"), dict):
            row["record"] = copy.deepcopy(payload["record"])
        if "segment" in payload and payload.get("segment") in self.segments:
            row["segment"] = str(payload["segment"])
        elif row["phase"] == "Resident":
            row["segment"] = self._segment_for(row["score"])
        row["updated_ts"] = float(now)
        if row["phase"] == "Resident":
            row["stage_ts"] = float(now)
        self.state["version"] += 1
        self._refresh_counts()
        self._emit_delta(entity_id, row, now)
        trigger = "sector_change" if row["phase"] == "Resident" else "update"
        self._record_transition(row["phase"], row["phase"], trigger,
                                entity_id, now)
        return True

    def _on_chain(self, subject, payload, meta, now):
        meta = meta or {}
        if str(meta.get("body") or "") == self.id:
            return
        payload = payload or {}
        if payload.get("op") != "put":
            return
        record = payload.get("record") or {}
        if record.get("phase") != "Resident":
            return
        record = copy.deepcopy(record)
        if payload.get("price") not in (None, ""):
            try:
                record.setdefault("price", float(payload.get("price")))
            except (TypeError, ValueError):
                pass
        entity_id = str(payload.get("id") or subject)
        score = float(record.get("score", 0.0) or 0.0)
        entities = self.state["entities"]
        row = entities.get(entity_id)
        if row is None:
            if len(entities) >= self.capacity:
                self.state["throughput"]["rejected"] += 1
                self._alert(self.id, "capacity",
                            "容量已满，拒收 %s" % entity_id, now)
                return
            entities[entity_id] = {
                "phase": "Resident", "score": score,
                "segment": self._segment_for(score),
                "entered_ts": float(now), "stage_ts": float(now),
                "updated_ts": float(now), "record": copy.deepcopy(record),
            }
            self.state["throughput"]["submitted"] += 1
            self.state["throughput"]["admitted"] += 1
            self._record_transition("", "Resident", "chain", entity_id, now)
        else:
            row["score"] = score
            row["segment"] = self._segment_for(score)
            row["record"] = copy.deepcopy(record)
            row["updated_ts"] = float(now)
        self.state["version"] += 1
        self._refresh_counts()
        self._emit_delta(entity_id, entities[entity_id], now)


# ---- 助手 ----

def _node(node_id, dsl=None):
    for item in (dsl or BUSINESS_DSL).get("bodies") or []:
        if item.get("id") == node_id:
            return item
    raise AssertionError("默认图缺少 %s 节点" % node_id)


def _machine_of(pool_id, dsl=None):
    params = _node(pool_id, dsl).get("params") or {}
    return _PoolReplay(
        pool_id,
        capacity=params.get("capacity", 8),
        expire_seconds=params.get("expire_seconds", 6.0),
        leave_grace=params.get("leave_grace", 2.0),
        admit_grace=params.get("admit_grace", 1.2),
        reside_grace=params.get("reside_grace", 1.2),
        alert_threshold=params.get("alert_threshold", 2),
        chain_from_delta=params.get("chain_from_delta", False),
        allow_reenter=params.get("allow_reenter", False),
    )


def _pool_inputs(graph, pool_id):
    """trace 只读重建输入：只取真实投递给该池的 processed 记录，
    按（处理帧, 流注册序, seq）排序（同帧内 timer.ticks 先于命令/增量）。"""
    inputs = []
    for rec in graph.trace.snapshot()["events"]:
        if rec.get("status") != "processed":
            continue
        if pool_id not in (rec.get("bodies") or []):
            continue
        env = rec.get("envelope") or {}
        kind = env.get("kind")
        if kind == "timer.tick" and env.get("subject") == pool_id:
            inputs.append((rec["iteration"], _STREAM_IDX["timer.ticks"],
                           rec["seq"], rec))
        elif kind == "pool.command":
            inputs.append((rec["iteration"], _STREAM_IDX["pool.command"],
                           rec["seq"], rec))
        elif kind == "pool.delta":
            inputs.append((rec["iteration"], _STREAM_IDX["pool.delta"],
                           rec["seq"], rec))
    inputs.sort(key=lambda item: item[:3])
    return [item[3] for item in inputs]


def _own_deltas(graph, pool_id):
    """某池自产 pool.delta 事件记录（meta.body＋产出流双归属过滤）。

    R1（任务11 工作1）：pool.delta.delay 流载有 delay1 透传副本
    （kind＝pool.delta、meta.body 保留原生产者）——仅按
    events_of_body 的 meta.body 归属会把副本计入原生产者。
    """
    return [
        rec for rec in graph.events_of_body(pool_id, "pool.delta")
        if rec.get("stream") == "pool.delta"
    ]


def _replay(graph, pool_id, dsl=None, machine=None):
    """第二源对账：独立机器重放 trace 输入后与真实体逐位比较。"""
    machine = machine if machine is not None else _machine_of(pool_id, dsl)
    for rec in _pool_inputs(graph, pool_id):
        env = rec["envelope"]
        machine.feed(env["cat"], env["kind"], env["subject"], env["ts"],
                     env["payload"], env["meta"])
    body = graph.body(pool_id)
    diffs = []

    def check(name, expected, actual):
        if expected != actual:
            diffs.append({"field": name, "expected": expected, "actual": actual})

    check("version", machine.state["version"], body.state["version"])
    check("entities", machine.state["entities"], body.state["entities"])
    check("throughput", machine.state["throughput"], body.state["throughput"])
    check("stage_counts", machine.state["stage_counts"], body.state["stage_counts"])
    check("applied_keys", machine.state["applied_keys"], body.state["applied_keys"])
    check("transitions", list(machine.transitions),
          [dict(t) for t in body.recent_transitions()])
    check("alerts", list(machine.alerts),
          [{"ts": a["ts"], "id": a["id"], "reason": a["reason"]}
           for a in body.recent_alerts()])
    real = []
    for rec in graph.trace.snapshot()["events"]:
        env = rec.get("envelope") or {}
        # R1（任务11 工作1）：meta.body 保留的延迟透传副本不在池产出流上，
        # 按产出流归属排除（副本归 delay1 产出，非池自产）。
        if ((env.get("meta") or {}).get("body") == pool_id
                and rec.get("stream") in _POOL_PRODUCE):
            real.append({"kind": env.get("kind"), "subject": env.get("subject"),
                         "ts": env.get("ts"), "payload": env.get("payload")})
    if len(real) != len(machine.emitted):
        diffs.append({"field": "emitted_count", "expected": len(machine.emitted),
                      "actual": len(real)})
    else:
        for i, (exp, got) in enumerate(zip(machine.emitted, real)):
            if (exp["kind"] != got["kind"] or exp["subject"] != got["subject"]
                    or exp["ts"] != got["ts"] or exp["payload"] != got["payload"]):
                diffs.append({"field": "emitted[%d]" % i, "expected": exp,
                              "actual": got})
    assert not diffs, "第二源对账失败 %s: %s" % (
        pool_id, json.dumps(diffs[:3], ensure_ascii=False, default=str))
    return machine


def _spy_transitions(machine):
    """挂接全量转换史（机器 deque 只留 20 条，spy 补全）。"""
    history = []
    inner = machine._record_transition

    def wrap(from_phase, to_phase, trigger, entity_id, now):
        history.append({"ts": float(now), "id": str(entity_id),
                        "from": str(from_phase), "to": str(to_phase),
                        "trigger": str(trigger)})
        return inner(from_phase, to_phase, trigger, entity_id, now)

    machine._record_transition = wrap
    return history


def _cmd(graph, symbol, op, score=None):
    """注入一条池写命令（ts 取当前时钟，处理在下一帧）。"""
    payload = {"op": op, "id": symbol}
    if score is not None:
        payload["score"] = score
    graph.submit("pool.command", "Cmd", "pool.command", symbol, payload)


def _cmd_meta(graph, symbol, op, meta, score=None):
    """注入带自定义 meta（幂等键/期望版本）的池写命令。"""
    payload = {"op": op, "id": symbol}
    if score is not None:
        payload["score"] = score
    event = new_event("Cmd", "pool.command", symbol, payload,
                      dict({"body": "test.inject"}, **meta),
                      ts=float(graph.clock.now()))
    assert graph.engine.submit("pool.command", event), "pool.command 注入被背压拒绝"


# ---- 一、结构与接线 ----

def test_dsl_nodes_and_engine_wiring(make_graph):
    """【pool｜用例｜正｜R-F01-146,163;R-F02-126,203;R-F04-269;R-F07-095;R-F10-017】双池 DSL 结构与引擎接线。"""
    candidate = _node(CANDIDATE_ID)
    assert candidate["type"] == "pool" and candidate["role"] == "pool"
    assert candidate["label"] == "候选池"
    assert candidate["subscribe"] == ["pool.command", "timer.ticks"]
    assert candidate["produce"] == ["pool.snapshot", "pool.delta", "pool.sorted", "pool.alert"]
    assert candidate["params"] == {
        "capacity": 5, "expire_seconds": 6.0, "leave_grace": 2.0,
        "admit_grace": 1.2, "reside_grace": 1.2, "alert_threshold": 1,
        "expire_interval": 2.0, "alert_interval": 3.0, "sector_interval": 5.0,
    }
    resident = _node(RESIDENT_ID)
    assert resident["type"] == "pool" and resident["role"] == "pool"
    assert resident["label"] == "停留池"
    # R1（任务11 工作1）：原值 ["pool.command", "pool.delta", "timer.ticks"]；
    # 链吸收改经 pool.resident.delay1 延迟闭环后订 pool.delta.delay。
    assert resident["subscribe"] == ["pool.command", "pool.delta.delay", "timer.ticks"]
    assert resident["produce"] == ["pool.snapshot", "pool.delta", "pool.sorted", "pool.alert"]
    assert resident["params"]["capacity"] == 3
    assert resident["params"]["expire_seconds"] == 12.0
    assert resident["params"]["alert_threshold"] == 2
    assert resident["params"]["chain_from_delta"] is True
    assert resident["params"]["chain_stream"] == "pool.delta.delay"  # R1 新增
    # R1（任务11 工作1）：链吸收延迟统一体（DS-CYCLE-01 同 exec/perf 环）
    delay1 = _node("pool.resident.delay1")
    assert delay1["type"] == "delay"
    assert delay1["subscribe"] == ["pool.delta"]
    assert delay1["produce"] == ["pool.delta.delay"]
    assert delay1["params"] == {"frames": 1}
    graph = make_graph()
    for pool_id in (CANDIDATE_ID, RESIDENT_ID):
        body = graph.body(pool_id)
        assert isinstance(body, PoolBody)
        node = _node(pool_id)
        assert body.subscribe == node["subscribe"]
        assert body.produce == node["produce"]
        assert body.state["schema"] == "pool.v1"
        assert body.state["capacity"] == node["params"]["capacity"]
    # F-OP-30 池读写分离：写唯一入口 pool.command，四条读接口产出
    assert WRITE_STREAM == "pool.command" and WRITE_KIND == "pool.command"
    assert READ_KINDS == ("pool.snapshot", "pool.delta", "pool.sorted", "pool.alert")
    assert WRITE_OPS == ("submit", "admit", "reside", "reject", "expire",
                         "exit", "reset", "update")
    assert graph.engine.subscription_table["pool.command"] == [CANDIDATE_ID, RESIDENT_ID]
    # R1（任务11 工作1）：原值 [RESIDENT_ID, "portfolio.weights"]；停留池改订
    # pool.delta.delay（链吸收经 delay1 延迟一帧），pool.delta 由 delay1 承接。
    assert graph.engine.subscription_table["pool.delta"] == ["pool.resident.delay1", "portfolio.weights"]
    assert graph.engine.subscription_table["pool.delta.delay"] == [RESIDENT_ID]  # R1 新增
    assert CANDIDATE_ID in graph.engine.body_table
    assert RESIDENT_ID in graph.engine.body_table
    assert "pool.resident.delay1" in graph.engine.body_table  # R1 新增


def test_state_machine_schema_and_transitions(make_graph):
    """【pool｜用例｜正｜R-F01-157;R-F02-030;R-F05-106;R-F07-016】生命周期五元组与转换表归属池角色 state。"""
    graph = make_graph()
    for pool_id in (CANDIDATE_ID, RESIDENT_ID):
        body = graph.body(pool_id)
        phases = body.state["phases"]
        assert phases == ["Candidate", "Admitted", "Resident", "Leaving", "Terminated"]
        assert len(set(phases)) == 5  # 五阶段唯一
        assert body.state["schema"] == "pool.v1"
        assert body.state["stage_counts"] == {phase: 0 for phase in phases}
        assert body.state["throughput"] == {
            "submitted": 0, "admitted": 0, "rejected": 0,
            "expired": 0, "terminated": 0}
        assert body.state["applied_keys"] == []
        assert body.state["version"] == 0
        assert dict(body.transitions) == EXPECTED_TRANSITIONS


def test_stage_counts_three_displays_consistency(make_graph):
    """【pool｜用例｜正｜R-F01-147,159;R-F02-123,326;R-F06-153】卡片三显示一致：state/summary/快照视图。"""
    graph = make_graph()
    graph.run(29)  # f29：最后快照后无命令波，视图与本体完全一致
    body = graph.body(CANDIDATE_ID)
    state = body.state
    recomputed = {phase: 0 for phase in state["phases"]}
    for row in state["entities"].values():
        recomputed[row["phase"]] += 1
    summary = body.pool_summary()
    assert summary["stage_counts"] == state["stage_counts"] == recomputed
    assert summary["version"] == state["version"] == 55
    assert summary["throughput"] == state["throughput"]
    assert summary["applied"] == len(state["applied_keys"])
    assert summary["count"] == len(state["entities"]) == 4
    assert summary["fill"] == round(4 / 5, 4)
    snapshots = graph.events_of_body(CANDIDATE_ID, "pool.snapshot")
    assert len(snapshots) == 17  # f29 及此前的 expire tick 数
    last = snapshots[-1]["envelope"]["payload"]
    assert last["version"] == 55
    assert last["count"] == 4 and last["fill"] == 0.8 and last["capacity"] == 5
    assert last["stage_counts"] == state["stage_counts"]
    expected_rows = []
    for entity_id in sorted(state["entities"]):
        row = state["entities"][entity_id]
        expected_rows.append({
            "id": entity_id, "phase": row["phase"], "score": row["score"],
            "segment": row["segment"], "entered_ts": row["entered_ts"],
            "updated_ts": row["updated_ts"],
        })
    assert last["entities"] == expected_rows
    sorted_views = graph.events_of_body(CANDIDATE_ID, "pool.sorted")
    assert len(sorted_views) == 17
    view = sorted_views[-1]["envelope"]["payload"]
    order = sorted(state["entities"],
                   key=lambda eid: (-state["entities"][eid]["score"], eid))
    assert view["ids"] == order
    assert view["scores"] == {eid: state["entities"][eid]["score"] for eid in order}
    assert view["order"] == "desc"
    _replay(graph, CANDIDATE_ID)


def test_timer_ring_unique_driver(make_graph):
    """【pool｜用例｜正｜R-F01-149,158,163;R-F05-419】池卡片外圈定时器环：双池各三环唯一驱动。"""
    graph = make_graph()
    for pool_id in (CANDIDATE_ID, RESIDENT_ID):
        specs = graph.body(pool_id).timer_registrations()
        assert len(specs) == 3
        by_kind = {spec["kind"]: spec for spec in specs}
        assert set(by_kind) == {"expire_tick", "alert_tick", "sector_check_tick"}
        assert by_kind["expire_tick"]["interval"] == 2.0
        assert by_kind["alert_tick"]["interval"] == 3.0
        assert by_kind["sector_check_tick"]["interval"] == 5.0
        assert all(spec["body_id"] == pool_id for spec in specs)
    entries = graph.timer_entries()
    pool_entries = [e for e in entries if e["body"] in (CANDIDATE_ID, RESIDENT_ID)]
    assert len(pool_entries) == 6  # 双池各 3 环，无第二套调度
    for pool_id in (CANDIDATE_ID, RESIDENT_ID):
        own = [e for e in pool_entries if e["body"] == pool_id]
        assert sorted(e["kind"] for e in own) == [
            "alert_tick", "expire_tick", "sector_check_tick"]
        assert {e["interval"] for e in own} == {2.0, 3.0, 5.0}
        # end_time None 注册进引擎后即 ENDLESS 哨兵（1e18，engine/timer.py L17）
        assert all(e["end_time"] == float(ENDLESS) for e in own)


# ---- 二、自然运行第二源 ----

def test_natural_candidate_second_source_replay(make_graph):
    """【pool｜用例｜正｜R-F02-123,132;R-F10-017】候选池 30 帧自然重放对账＋f30 锚。"""
    graph = make_graph()
    graph.run(30)
    _replay(graph, CANDIDATE_ID)
    body = graph.body(CANDIDATE_ID)
    state = body.state
    assert state["version"] == 62
    assert state["throughput"] == {"submitted": 4, "admitted": 4, "rejected": 0,
                                   "expired": 4, "terminated": 4}
    assert len(state["applied_keys"]) == 46
    assert len(state["entities"]) == 4
    assert {eid: row["score"] for eid, row in state["entities"].items()} == {
        "000001.SZ": 58.0, "000858.SZ": 54.0,
        "600000.SH": 61.0, "600519.SH": 173.0}
    assert all(row["segment"] == "hot" for row in state["entities"].values())
    assert all(row["phase"] == "Terminated" for row in state["entities"].values())
    assert body.recent_alerts() == []
    assert len(_own_deltas(graph, CANDIDATE_ID)) == 62  # R1：改 _own_deltas 排除 delay1 透传副本（值不变）
    assert len(graph.events_of_body(CANDIDATE_ID, "pool.snapshot")) == 18
    assert len(graph.events_of_body(CANDIDATE_ID, "pool.sorted")) == 18


def test_natural_resident_second_source_replay(make_graph):
    """【pool｜用例｜正｜R-F02-123,132;R-F02-224】停留池 30 帧自然重放对账＋告警分解。"""
    graph = make_graph()
    graph.run(30)
    _replay(graph, RESIDENT_ID)
    body = graph.body(RESIDENT_ID)
    state = body.state
    assert state["version"] == 56
    assert state["throughput"] == {"submitted": 3, "admitted": 3, "rejected": 14,
                                   "expired": 3, "terminated": 3}
    assert len(state["applied_keys"]) == 46
    assert len(state["entities"]) == 3
    reasons = {}
    for alert in body.recent_alerts():
        reasons[alert["reason"]] = reasons.get(alert["reason"], 0) + 1
    assert reasons == {"capacity": 14, "near_capacity": 5}
    assert len(_own_deltas(graph, RESIDENT_ID)) == 56  # R1（任务11 工作1）：原值 56；链吸收经 delay1 延迟 1 帧后按实际重锚


def test_natural_lifecycle_timeline(make_graph):
    """【pool｜用例｜正｜R-F01-151,157,158;R-F05-419】候选池生命周期可视化：逐标的精确时间线。"""
    graph = make_graph()
    machine = _machine_of(CANDIDATE_ID)
    history = _spy_transitions(machine)
    graph.run(30)
    _replay(graph, CANDIDATE_ID, machine=machine)
    for symbol in SYMBOLS:
        own = [t for t in history if t["id"] == symbol]
        # 首波：建仓＋刷新同 ts
        assert [(t["trigger"], t["ts"]) for t in own[:2]] == [
            ("submit", TS_SUBMIT), ("update", TS_SUBMIT)]
        # 阶段推进四步锚（Tmr fire 帧即处理帧）
        firsts = {}
        for t in own:
            firsts.setdefault(t["trigger"], t["ts"])
        assert firsts["admit"] == TS_ADMIT
        assert firsts["reside"] == TS_RESIDE
        assert firsts["expire"] == TS_EXPIRE
        assert firsts["exit"] == TS_EXIT
        triggers = [t["trigger"] for t in own]
        assert (triggers.index("admit") < triggers.index("reside")
                < triggers.index("expire") < triggers.index("exit"))
        assert own[2]["from"] == "Candidate" and own[2]["to"] == "Admitted"
        assert own[3]["from"] == "Admitted" and own[3]["to"] == "Resident"
        # 出场后：全部为 Terminated 自环刷新
        exit_idx = triggers.index("exit")
        assert all(t["from"] == "Terminated" and t["trigger"] == "update"
                   for t in own[exit_idx + 1:])


def test_natural_command_waves_structure(make_graph):
    """【pool｜用例｜正｜R-F01-146,171;R-F07-095】自然命令波：处理帧分波、幂等键结构与命令源。"""
    graph = make_graph()
    graph.run(30)
    commands = graph.trace_events(kind="pool.command", status="processed")
    assert len(commands) == 46
    by_frame = {}
    for rec in commands:
        by_frame.setdefault(rec["iteration"], []).append(rec)
    assert {frame: len(items) for frame, items in by_frame.items()} == WAVES
    first_wave = by_frame[20]
    assert all(rec["envelope"]["ts"] == TS_SUBMIT for rec in first_wave)
    assert all(rec["envelope"]["payload"]["op"] == "submit" for rec in first_wave)
    assert {rec["envelope"]["meta"]["body"] for rec in first_wave} == {"signal.threshold"}
    assert len({rec["envelope"]["payload"]["id"] for rec in first_wave}) == 4
    for rec in first_wave:
        payload = rec["envelope"]["payload"]
        meta = rec["envelope"]["meta"]
        assert payload["id"] in SYMBOLS
        assert meta["idempotency_key"] == "signal:%s:%s:%s" % (
            payload["id"], payload["record"]["factor"], payload["score"])


# ---- 三、写接口注入（BIG_GRACES：定时器不推进阶段） ----

def test_write_submit_creates_candidate(make_graph):
    """【pool｜用例｜正｜R-F01-171;R-F07-095】写接口 submit 建仓 Candidate。"""
    variant = dsl_variant(CANDIDATE_ID, params=BIG_GRACES)
    graph = make_graph(dsl=variant)
    _cmd(graph, "000001.SZ", "submit", 72)
    graph.run(1)
    body = graph.body(CANDIDATE_ID)
    row = body.state["entities"]["000001.SZ"]
    assert row["phase"] == "Candidate"
    assert row["score"] == 72.0
    assert row["segment"] == "hot"
    assert row["record"] == {}
    assert body.state["throughput"] == {"submitted": 1, "admitted": 0,
                                        "rejected": 0, "expired": 0, "terminated": 0}
    assert body.state["version"] == 1
    assert body.state["stage_counts"] == {"Candidate": 1, "Admitted": 0,
                                          "Resident": 0, "Leaving": 0, "Terminated": 0}
    assert body.state["applied_keys"] == []
    assert [dict(t) for t in body.recent_transitions()] == [
        {"ts": 0.0, "id": "000001.SZ", "from": "", "to": "Candidate",
         "trigger": "submit"}]
    deltas = graph.events_of_body(CANDIDATE_ID, "pool.delta")
    assert len(deltas) == 1
    assert deltas[0]["envelope"]["payload"]["record"]["phase"] == "Candidate"
    _replay(graph, CANDIDATE_ID, machine=_machine_of(CANDIDATE_ID, variant))


def test_write_idempotency_dedup(make_graph):
    """【pool｜用例｜正｜R-F01-171】写接口幂等键去重：重复键静默吞掉。"""
    variant = dsl_variant(CANDIDATE_ID, params=BIG_GRACES)
    graph = make_graph(dsl=variant)
    _cmd_meta(graph, "000001.SZ", "submit", {"idempotency_key": "test:pool:001"}, 72)
    graph.run(1)
    _cmd_meta(graph, "000001.SZ", "submit", {"idempotency_key": "test:pool:001"}, 99)
    graph.run(1)
    body = graph.body(CANDIDATE_ID)
    assert body.state["version"] == 1  # 第二条被幂等吞掉
    assert body.state["applied_keys"] == ["test:pool:001"]
    assert body.state["entities"]["000001.SZ"]["score"] == 72.0
    assert len(graph.events_of_body(CANDIDATE_ID, "pool.delta")) == 1
    _replay(graph, CANDIDATE_ID, machine=_machine_of(CANDIDATE_ID, variant))


def test_write_expected_version_stale_rejected(make_graph):
    """【pool｜用例｜正｜R-F01-171】期望版本不匹配：stale_version 告警且不应用。"""
    variant = dsl_variant(CANDIDATE_ID, params=BIG_GRACES)
    graph = make_graph(dsl=variant)
    _cmd_meta(graph, "000001.SZ", "submit", {"expected_version": 99}, 5)
    graph.run(1)
    body = graph.body(CANDIDATE_ID)
    assert body.state["version"] == 0
    assert body.state["entities"] == {}
    assert body.state["applied_keys"] == []
    alerts = body.recent_alerts()
    assert len(alerts) == 1
    assert alerts[0]["reason"] == "stale_version"
    assert alerts[0]["id"] == "000001.SZ"
    alert_events = graph.events_of_body(CANDIDATE_ID, "pool.alert")
    assert alert_events[-1]["envelope"]["payload"]["detail"] == "期望版本 99，当前版本 0"
    _replay(graph, CANDIDATE_ID, machine=_machine_of(CANDIDATE_ID, variant))


def test_write_expected_version_match_applied(make_graph):
    """【pool｜用例｜正｜R-F01-171】期望版本匹配：命令应用并记录键。"""
    variant = dsl_variant(CANDIDATE_ID, params=BIG_GRACES)
    graph = make_graph(dsl=variant)
    _cmd_meta(graph, "000001.SZ", "submit",
              {"idempotency_key": "test:v:1", "expected_version": 0}, 72)
    graph.run(1)
    _cmd_meta(graph, "000001.SZ", "update",
              {"idempotency_key": "test:v:2", "expected_version": 1}, 58)
    graph.run(1)
    body = graph.body(CANDIDATE_ID)
    assert body.state["version"] == 2
    assert body.state["applied_keys"] == ["test:v:1", "test:v:2"]
    assert body.state["entities"]["000001.SZ"]["score"] == 58.0
    _replay(graph, CANDIDATE_ID, machine=_machine_of(CANDIDATE_ID, variant))


def test_write_submit_refresh_score_update(make_graph):
    """【pool｜用例｜正｜R-F01-171】已存在标的重复 submit：刷新而非重建。"""
    variant = dsl_variant(CANDIDATE_ID, params=BIG_GRACES)
    graph = make_graph(dsl=variant)
    _cmd(graph, "000001.SZ", "submit", 72)
    graph.run(1)
    refresh_ts = graph.clock.now()
    _cmd(graph, "000001.SZ", "submit", 58)
    graph.run(1)
    body = graph.body(CANDIDATE_ID)
    row = body.state["entities"]["000001.SZ"]
    assert row["score"] == 58.0 and row["phase"] == "Candidate"
    assert row["updated_ts"] == refresh_ts
    assert body.state["throughput"]["submitted"] == 1  # 刷新不重复计数
    assert body.state["version"] == 2
    transitions = [dict(t) for t in body.recent_transitions()]
    assert [t["trigger"] for t in transitions] == ["submit", "update"]
    assert transitions[1]["from"] == "Candidate" and transitions[1]["to"] == "Candidate"
    _replay(graph, CANDIDATE_ID, machine=_machine_of(CANDIDATE_ID, variant))


def test_write_capacity_reject_alert(make_graph):
    """【pool｜用例｜正｜R-F01-171;R-F02-224】容量满拒收：告警精确、版本不推、键不记。"""
    variant = dsl_variant(CANDIDATE_ID, params=BIG_GRACES)
    graph = make_graph(dsl=variant)
    for symbol in ("000001.SZ", "000858.SZ", "600000.SH", "600519.SH", "600600.SH"):
        _cmd(graph, symbol, "submit", 5)
    graph.run(1)
    body = graph.body(CANDIDATE_ID)
    assert len(body.state["entities"]) == 5
    assert body.state["version"] == 5
    _cmd(graph, "601398.SH", "submit", 5)
    graph.run(1)
    state = body.state
    assert len(state["entities"]) == 5
    assert "601398.SH" not in state["entities"]
    assert state["throughput"]["rejected"] == 1
    assert state["version"] == 5  # 拒收不推版本
    alerts = body.recent_alerts()
    assert len(alerts) == 1
    assert alerts[0]["reason"] == "capacity" and alerts[0]["id"] == CANDIDATE_ID
    alert_events = graph.events_of_body(CANDIDATE_ID, "pool.alert")
    assert alert_events[-1]["envelope"]["payload"]["detail"] == "容量已满（5/5），拒收 601398.SH"
    _replay(graph, CANDIDATE_ID, machine=_machine_of(CANDIDATE_ID, variant))


def test_write_unknown_op_default_branch(make_graph):
    """【pool｜用例｜正｜R-F01-171】未知写操作默认分支：告警且不应用。"""
    variant = dsl_variant(CANDIDATE_ID, params=BIG_GRACES)
    graph = make_graph(dsl=variant)
    _cmd(graph, "000001.SZ", "promote")
    graph.run(1)
    body = graph.body(CANDIDATE_ID)
    assert body.state["version"] == 0
    alerts = body.recent_alerts()
    assert len(alerts) == 1
    assert alerts[0]["reason"] == "invalid_transition"
    alert_events = graph.events_of_body(CANDIDATE_ID, "pool.alert")
    assert alert_events[-1]["envelope"]["payload"]["detail"] == "未知写操作: 'promote'"
    _replay(graph, CANDIDATE_ID, machine=_machine_of(CANDIDATE_ID, variant))


def test_write_missing_entity_alert(make_graph):
    """【pool｜用例｜正｜R-F01-171】对不存在实体的写操作：实体不存在告警。"""
    variant = dsl_variant(CANDIDATE_ID, params=BIG_GRACES)
    graph = make_graph(dsl=variant)
    _cmd(graph, "000001.SZ", "update", 5)
    _cmd(graph, "000001.SZ", "admit")
    graph.run(1)
    body = graph.body(CANDIDATE_ID)
    assert body.state["version"] == 0
    assert body.state["entities"] == {}
    alerts = body.recent_alerts()
    assert len(alerts) == 2
    assert all(alert["reason"] == "invalid_transition" for alert in alerts)
    alert_events = graph.events_of_body(CANDIDATE_ID, "pool.alert")
    assert all(event["envelope"]["payload"]["detail"] == "实体不存在" for event in alert_events)
    assert len(alert_events) == 2
    _replay(graph, CANDIDATE_ID, machine=_machine_of(CANDIDATE_ID, variant))


def test_write_invalid_transition_alert(make_graph):
    """【pool｜用例｜正｜R-F01-171;R-F05-153】非法转换：双重 admit 告警且不应用。"""
    variant = dsl_variant(CANDIDATE_ID, params=BIG_GRACES)
    graph = make_graph(dsl=variant)
    _cmd(graph, "000001.SZ", "submit", 5)
    graph.run(1)
    _cmd(graph, "000001.SZ", "admit")
    graph.run(1)
    _cmd(graph, "000001.SZ", "admit")
    graph.run(1)
    body = graph.body(CANDIDATE_ID)
    assert body.state["version"] == 2  # 第三条非法，未推版本
    assert body.state["entities"]["000001.SZ"]["phase"] == "Admitted"
    alerts = body.recent_alerts()
    assert len(alerts) == 1
    assert alerts[0]["reason"] == "invalid_transition"
    alert_events = graph.events_of_body(CANDIDATE_ID, "pool.alert")
    assert alert_events[-1]["envelope"]["payload"]["detail"] == "非法转换 Admitted --admit-->"
    _replay(graph, CANDIDATE_ID, machine=_machine_of(CANDIDATE_ID, variant))


def test_write_reject_and_reset_ops(make_graph):
    """【pool｜用例｜正｜R-F01-157,171】reject/reset 操作：出场与回收再造。"""
    variant = dsl_variant(CANDIDATE_ID, params=BIG_GRACES)
    graph = make_graph(dsl=variant)
    _cmd(graph, "000001.SZ", "submit", 5)
    graph.run(1)
    _cmd(graph, "000001.SZ", "reject")
    graph.run(1)
    _cmd(graph, "000001.SZ", "reset")
    graph.run(1)
    body = graph.body(CANDIDATE_ID)
    assert body.state["version"] == 3
    assert body.state["entities"]["000001.SZ"]["phase"] == "Candidate"
    assert body.state["throughput"] == {"submitted": 1, "admitted": 0,
                                        "rejected": 0, "expired": 0, "terminated": 1}
    transitions = [dict(t) for t in body.recent_transitions()]
    assert [(t["trigger"], t["from"], t["to"]) for t in transitions] == [
        ("submit", "", "Candidate"),
        ("reject", "Candidate", "Terminated"),
        ("reset", "Terminated", "Candidate"),
    ]
    _replay(graph, CANDIDATE_ID, machine=_machine_of(CANDIDATE_ID, variant))


def test_write_full_lifecycle_via_commands(make_graph):
    """【pool｜用例｜正｜R-F01-157,158;R-F05-153】命令驱动完整五段生命周期与吞吐计数。"""
    variant = dsl_variant(CANDIDATE_ID, params=BIG_GRACES)
    graph = make_graph(dsl=variant)
    _cmd(graph, "000001.SZ", "submit", 5)
    graph.run(1)
    _cmd(graph, "000001.SZ", "admit")
    graph.run(1)
    _cmd(graph, "000001.SZ", "reside")
    graph.run(1)
    _cmd(graph, "000001.SZ", "expire")
    graph.run(1)
    _cmd(graph, "000001.SZ", "exit")
    graph.run(1)
    body = graph.body(CANDIDATE_ID)
    assert body.state["version"] == 5
    assert body.state["entities"]["000001.SZ"]["phase"] == "Terminated"
    assert body.state["throughput"] == {"submitted": 1, "admitted": 1,
                                        "rejected": 0, "expired": 1, "terminated": 1}
    transitions = [dict(t) for t in body.recent_transitions()]
    assert [(t["trigger"], t["from"], t["to"]) for t in transitions] == [
        ("submit", "", "Candidate"),
        ("admit", "Candidate", "Admitted"),
        ("reside", "Admitted", "Resident"),
        ("expire", "Resident", "Leaving"),
        ("exit", "Leaving", "Terminated"),
    ]
    assert len(_own_deltas(graph, CANDIDATE_ID)) == 5  # R1：改 _own_deltas 排除 delay1 透传副本（值不变）
    _replay(graph, CANDIDATE_ID, machine=_machine_of(CANDIDATE_ID, variant))


def test_write_resident_update_sector_change_trigger(make_graph):
    """【pool｜用例｜正｜R-F02-126;R-F05-153】update 操作双分支：Resident 即时 sector_change，Candidate 保 segment。"""
    variant = dsl_variant(CANDIDATE_ID, params=BIG_GRACES)
    graph = make_graph(dsl=variant)
    _cmd(graph, "000001.SZ", "submit", 5)
    graph.run(1)
    _cmd(graph, "000001.SZ", "admit")
    graph.run(1)
    _cmd(graph, "000001.SZ", "reside")
    graph.run(1)
    resident_update_ts = graph.clock.now()
    _cmd(graph, "000001.SZ", "update", 0)
    graph.run(1)
    body = graph.body(CANDIDATE_ID)
    row = body.state["entities"]["000001.SZ"]
    assert row["phase"] == "Resident" and row["score"] == 0.0
    assert row["segment"] == "cold"  # Resident 刷新即时重算分段
    assert row["stage_ts"] == resident_update_ts
    assert row["updated_ts"] == resident_update_ts
    candidate_submit_ts = graph.clock.now()  # 注入命令的 ts 在 run 前采样
    _cmd(graph, "000858.SZ", "submit", 5)
    graph.run(1)
    _cmd(graph, "000858.SZ", "update", 0)
    graph.run(1)
    other = body.state["entities"]["000858.SZ"]
    assert other["phase"] == "Candidate" and other["score"] == 0.0
    assert other["segment"] == "hot"  # 非 Resident 不重算分段
    assert other["stage_ts"] == candidate_submit_ts  # stage_ts 不动
    transitions = [dict(t) for t in body.recent_transitions()]
    by_id = {}
    for t in transitions:
        by_id.setdefault(t["id"], []).append(t)
    assert [t["trigger"] for t in by_id["000001.SZ"][-1:]] == ["sector_change"]
    assert by_id["000001.SZ"][-1]["from"] == "Resident" and by_id["000001.SZ"][-1]["to"] == "Resident"
    assert by_id["000858.SZ"][-1]["trigger"] == "update"
    _replay(graph, CANDIDATE_ID, machine=_machine_of(CANDIDATE_ID, variant))


def test_write_allow_reenter_variant(make_graph):
    """【pool｜用例｜正｜R-F01-171】allow_reenter 变体：Terminated 再 submit 重入。"""
    variant = dsl_variant(CANDIDATE_ID, params=dict(BIG_GRACES, allow_reenter=True))
    graph = make_graph(dsl=variant)
    _cmd(graph, "000001.SZ", "submit", 5)
    graph.run(1)
    _cmd(graph, "000001.SZ", "reject")
    graph.run(1)
    reenter_ts = graph.clock.now()
    _cmd(graph, "000001.SZ", "submit", 7)
    graph.run(1)
    body = graph.body(CANDIDATE_ID)
    row = body.state["entities"]["000001.SZ"]
    assert row["phase"] == "Candidate" and row["score"] == 7.0
    assert row["entered_ts"] == reenter_ts and row["stage_ts"] == reenter_ts
    assert body.state["throughput"]["submitted"] == 2  # 重入重新计数
    assert body.state["version"] == 3
    transitions = [dict(t) for t in body.recent_transitions()]
    assert [(t["trigger"], t["from"], t["to"]) for t in transitions] == [
        ("submit", "", "Candidate"),
        ("reject", "Candidate", "Terminated"),
        ("submit", "", "Candidate"),
    ]
    _replay(graph, CANDIDATE_ID, machine=_machine_of(CANDIDATE_ID, variant))


def test_alert_tick_low_score_and_near_capacity(make_graph):
    """【pool｜用例｜正｜R-F01-149;R-F02-224;R-F05-153】告警环双分支：低分实体＋池近容。"""
    variant = dsl_variant(CANDIDATE_ID, params=BIG_GRACES)
    graph = make_graph(dsl=variant)
    _cmd(graph, "000001.SZ", "submit", 0)
    graph.run(1)
    _cmd(graph, "000001.SZ", "admit")
    graph.run(1)
    _cmd(graph, "000001.SZ", "reside")
    graph.run(1)
    for symbol in ("000858.SZ", "600000.SH", "600519.SH", "600600.SH"):
        _cmd(graph, symbol, "submit", 5)
    graph.run(2)  # f4 建仓 4 个；f5 告警环触发
    body = graph.body(CANDIDATE_ID)
    assert len(body.state["entities"]) == 5
    alerts = body.recent_alerts()
    assert {alert["reason"] for alert in alerts} == {"low_score", "near_capacity"}
    alert_events = graph.events_of_body(CANDIDATE_ID, "pool.alert")
    details = {event["envelope"]["payload"]["reason"]: event["envelope"]["payload"]["detail"]
               for event in alert_events}
    assert details["low_score"] == "分数 0.0000 低于阈值 1"
    assert details["near_capacity"] == "容量使用率 1.0000"
    _replay(graph, CANDIDATE_ID, machine=_machine_of(CANDIDATE_ID, variant))


def test_sector_tick_recompute(make_graph):
    """【pool｜用例｜正｜R-F01-149;R-F02-126】分段检查环：segment 漂移在 sector tick 重算。"""
    variant = dsl_variant(CANDIDATE_ID, params=BIG_GRACES)
    graph = make_graph(dsl=variant)
    _cmd(graph, "000001.SZ", "submit", 0)  # cold
    graph.run(1)
    _cmd(graph, "000001.SZ", "update", 5)  # Candidate：不重算 segment
    graph.run(1)
    body = graph.body(CANDIDATE_ID)
    assert body.state["entities"]["000001.SZ"]["segment"] == "cold"
    assert body.state["version"] == 2
    graph.run(3)  # f5 sector_check_tick
    sector_ticks = [rec for rec in graph.trace_events(kind="timer.tick", status="processed")
                    if rec["envelope"]["subject"] == CANDIDATE_ID
                    and rec["envelope"]["payload"]["kind"] == "sector_check_tick"]
    assert len(sector_ticks) == 1
    tick_ts = sector_ticks[0]["envelope"]["ts"]
    row = body.state["entities"]["000001.SZ"]
    assert row["segment"] == "hot"  # tick 时按新分数重算
    assert body.state["version"] == 3
    transitions = [dict(t) for t in body.recent_transitions()]
    assert transitions[-1] == {"ts": tick_ts, "id": "000001.SZ",
                               "from": "Candidate", "to": "Candidate",
                               "trigger": "sector_change"}
    _replay(graph, CANDIDATE_ID, machine=_machine_of(CANDIDATE_ID, variant))


# ---- 四、池角色模板与可观测性 ----

def test_pool_role_template_subclasses(make_graph):
    """【pool｜用例｜正｜R-F01-146;R-F10-017,018,019】池角色模板：持仓簿/订单簿子类交付。"""
    book = PositionBookBody("test.position_book")
    assert isinstance(book, PoolBody)
    assert book.state["phases"] == ["Flat", "Opening", "Open", "Reducing", "Closed"]
    assert book.state["schema"] == "position_book.v1"
    orders = OrderBookBody("test.order_book")
    assert isinstance(orders, PoolBody)
    assert orders.state["phases"] == ["Draft", "Submitted", "Partial", "Filled", "Cancelled"]
    assert orders.state["schema"] == "order_book.v1"
    for body in (book, orders):
        specs = body.timer_registrations()
        assert len(specs) == 3
        assert {spec["kind"] for spec in specs} == {
            "expire_tick", "alert_tick", "sector_check_tick"}
    graph = make_graph()
    ledger = graph.body("position.book")
    assert not isinstance(ledger, PositionBookBody)
    assert type(ledger).__name__ == "PositionLedgerBody"  # DSL 用台账体，非池模板


def test_version_delta_invariant(make_graph):
    """【pool｜用例｜正｜R-F02-132;R-F05-153】版本不变式：version == 自产 pool.delta 数。"""
    graph = make_graph()
    graph.run(30)
    for pool_id in (CANDIDATE_ID, RESIDENT_ID):
        body = graph.body(pool_id)
        deltas = _own_deltas(graph, pool_id)  # R1：自产 delta 归属叠加产出流过滤
        assert body.state["version"] == len(deltas), pool_id
    assert graph.body(CANDIDATE_ID).state["version"] == 62
    assert graph.body(RESIDENT_ID).state["version"] == 56


def test_observability_throughput_and_deques(make_graph):
    """【pool｜用例｜正｜R-F01-147;R-F02-224】池进出停留可观测：吞吐字典＋20 条环形缓冲。"""
    graph = make_graph()
    graph.run(30)
    candidate = graph.body(CANDIDATE_ID)
    resident = graph.body(RESIDENT_ID)
    assert candidate.state["throughput"] == {"submitted": 4, "admitted": 4,
                                             "rejected": 0, "expired": 4, "terminated": 4}
    assert resident.state["throughput"] == {"submitted": 3, "admitted": 3,
                                            "rejected": 14, "expired": 3, "terminated": 3}
    assert len(candidate.recent_transitions()) == 20  # deque 环形缓冲封顶
    assert len(resident.recent_transitions()) == 20
    assert len(candidate.recent_alerts()) == 0
    assert len(resident.recent_alerts()) == 19
    summary = candidate.pool_summary()
    assert summary["alerts"] == 0 and summary["transitions"] == 20
    assert summary["applied"] == 46
    resident_summary = resident.pool_summary()
    assert resident_summary["alerts"] == 19 and resident_summary["transitions"] == 20


# ---- 五、变体 ----

def test_chain_isolation_variant(make_graph):
    """【pool｜用例｜正｜R-F02-123,132】链式吸收变体：停留池仅靠 pool.delta 吸收。"""
    variant = dsl_variant(RESIDENT_ID, subscribe=["pool.delta", "timer.ticks"])
    graph = make_graph(dsl=variant)
    machine = _machine_of(RESIDENT_ID, variant)
    history = _spy_transitions(machine)
    graph.run(30)
    _replay(graph, RESIDENT_ID, machine=machine)
    body = graph.body(RESIDENT_ID)
    state = body.state
    assert len(state["entities"]) == 3
    assert state["throughput"]["submitted"] == 3
    assert state["throughput"]["admitted"] == 3
    assert state["throughput"]["expired"] == 0
    assert state["throughput"]["terminated"] == 0
    assert state["throughput"]["rejected"] >= 1  # 第 4 标的 Resident delta 被拒
    assert state["applied_keys"] == []  # 无命令流，无幂等键
    chain_events = [t for t in history if t["trigger"] == "chain"]
    assert len(chain_events) == 3
    assert all(t["from"] == "" and t["to"] == "Resident" for t in chain_events)
    assert {t["id"] for t in chain_events} <= set(SYMBOLS)
    assert state["version"] == len(_own_deltas(graph, RESIDENT_ID))  # R1：自产 delta 归属叠加产出流过滤


def test_admit_grace_boundary_variant(make_graph):
    """【pool｜用例｜正｜R-F01-158;R-F05-419】admit 宽限边界：3.0 宽限改变 admit tick。"""
    variant = dsl_variant(CANDIDATE_ID, params={"admit_grace": 3.0})
    graph = make_graph(dsl=variant)
    machine = _machine_of(CANDIDATE_ID, variant)
    history = _spy_transitions(machine)
    _cmd(graph, "000001.SZ", "submit", 5)  # ts 0.0 → f1 Candidate
    graph.run(2)  # f2 expire tick(2.4)：2.4 < 3.0 不 admit
    assert graph.body(CANDIDATE_ID).state["entities"]["000001.SZ"]["phase"] == "Candidate"
    graph.run(2)  # f4 expire tick(4.8)：4.8 ≥ 3.0 admit
    expire_ticks = [rec for rec in graph.trace_events(kind="timer.tick", status="processed")
                    if rec["envelope"]["subject"] == CANDIDATE_ID
                    and rec["envelope"]["payload"]["kind"] == "expire_tick"]
    assert len(expire_ticks) == 2
    second_tick_ts = expire_ticks[1]["envelope"]["ts"]
    assert graph.body(CANDIDATE_ID).state["entities"]["000001.SZ"]["phase"] == "Admitted"
    _replay(graph, CANDIDATE_ID, machine=machine)  # 机器吃满输入，spy 才有历史
    assert history[0] == {"ts": 0.0, "id": "000001.SZ", "from": "",
                          "to": "Candidate", "trigger": "submit"}
    assert history[1] == {"ts": second_tick_ts, "id": "000001.SZ",
                          "from": "Candidate", "to": "Admitted", "trigger": "admit"}
    assert len(history) == 2


def test_expire_seconds_boundary_variant(make_graph):
    """【pool｜用例｜正｜R-F01-158;R-F05-419】到期时长边界：13.5 推迟 expire 一帧。"""
    variant = dsl_variant(RESIDENT_ID, params={"expire_seconds": 13.5})
    graph = make_graph(dsl=variant)
    machine = _machine_of(RESIDENT_ID, variant)
    history = _spy_transitions(machine)
    graph.run(27)
    _replay(graph, RESIDENT_ID, machine=machine)
    expire_ts = [t["ts"] for t in history if t["trigger"] == "expire"]
    assert expire_ts and expire_ts[0] == TS_EXIT  # f26 tick，f24 不再到期
    assert all(ts >= TS_EXIT for ts in expire_ts)


def test_alert_threshold_variant(make_graph):
    """【pool｜用例｜正｜R-F02-224;R-F05-153】告警阈值变体：200 阈值全池低分告警。"""
    variant = dsl_variant(CANDIDATE_ID, params={"alert_threshold": 200})
    graph = make_graph()
    graph2 = make_graph(dsl=variant)
    graph.run(26)
    graph2.run(26)
    _replay(graph2, CANDIDATE_ID, machine=_machine_of(CANDIDATE_ID, variant))
    body = graph2.body(CANDIDATE_ID)
    alerts = body.recent_alerts()
    assert alerts
    assert all(alert["reason"] == "low_score" for alert in alerts)
    alert_events = graph2.events_of_body(CANDIDATE_ID, "pool.alert")
    assert len(alert_events) == len(alerts)
    for event in alert_events:
        detail = event["envelope"]["payload"]["detail"]
        assert detail.startswith("分数 ") and detail.endswith("低于阈值 200")
    # 默认阈值 1：自然分数全部高分，无低分告警
    assert graph.body(CANDIDATE_ID).recent_alerts() == []


def test_custom_phases_lifecycle_optional(make_graph):
    """【pool｜用例｜正｜R-F07-089;R-F05-106】自定义五元组 phases：生命周期可选、状态机任意。"""
    variant = dsl_variant(CANDIDATE_ID, params={"phases": ["P0", "P1", "P2", "P3", "P4"]})
    graph = make_graph(dsl=variant)
    _cmd(graph, "300750.SZ", "submit", 5)  # 自然波之外的标的，不与四标的重叠
    graph.run(1)
    _cmd(graph, "300750.SZ", "admit")
    graph.run(1)
    graph.run(28)  # 自然波 f20+ 再进 4 个标的，定时器对自定义相位惰性
    body = graph.body(CANDIDATE_ID)
    state = body.state
    assert state["phases"] == ["P0", "P1", "P2", "P3", "P4"]
    assert state["schema"] == "pool.v1"
    assert len(state["entities"]) == 5  # 注入 1＋自然 4，容量 5 恰满
    assert state["entities"]["300750.SZ"]["phase"] == "P1"
    natural = [eid for eid in state["entities"] if eid != "300750.SZ"]
    assert len(natural) == 4
    assert all(state["entities"][eid]["phase"] == "P0" for eid in natural)
    assert state["stage_counts"] == {"P0": 4, "P1": 1, "P2": 0, "P3": 0, "P4": 0}
    # 定时器对自定义相位惰性：30 帧内无人越过 P1
    assert all(row["phase"] in ("P0", "P1") for row in state["entities"].values())
    transitions = [dict(t) for t in body.recent_transitions()]
    assert transitions
    assert all(t["trigger"] in ("submit", "update", "sector_change")
               for t in transitions)
    assert state["version"] == len(_own_deltas(graph, CANDIDATE_ID))  # R1：自产 delta 归属叠加产出流过滤


# ---- 六、配置反例与静默强转 ----

_T3_CASES = [
    ("cap-0", {"capacity": 0},
     "capacity 必须是正整数: 0"),
    ("cap-neg", {"capacity": -1},
     "capacity 必须是正整数: -1"),
    ("cap-str", {"capacity": "x"},
     "capacity 必须是正整数: 'x'"),
    ("cap-float", {"capacity": 1.5},
     "capacity 必须是正整数: 1.5"),
    ("cap-bool", {"capacity": True},
     "capacity 必须是正整数: True"),
    ("exp-0", {"expire_seconds": 0},
     "expire_seconds 必须为正数: 0"),
    ("exp-neg", {"expire_seconds": -1},
     "expire_seconds 必须为正数: -1"),
    ("exp-str", {"expire_seconds": "x"},
     "expire_seconds 必须为正数: 'x'"),
    ("exp-bool", {"expire_seconds": True},
     "expire_seconds 必须为正数: True"),
    ("seg-list", {"segments": []},
     "segments 必须是非空列表"),
    ("seg-tuple", {"segments": ()},
     "segments 必须是非空列表"),
    ("seg-str", {"segments": ""},
     "segments 必须是非空列表"),
    ("seg-dict", {"segments": {}},
     "segments 必须是非空列表"),
    ("phases-short", {"phases": ["A", "B", "C"]},
     "phases 必须是五元组"),
    ("phases-str", {"phases": "abc"},
     "phases 必须是五元组"),
]


@pytest.mark.parametrize("params,detail", [case[1:] for case in _T3_CASES],
                         ids=[case[0] for case in _T3_CASES])
def test_config_t3_counterexamples(make_graph, params, detail):
    """【pool｜用例｜反｜R-F02-126;R-F04-269】T3 配置反例：capacity/expire/segments/phases 越界全拒。"""
    dsl = dsl_variant(CANDIDATE_ID, params=params)
    expected = ("配置类型校验失败 1 项: [T3] 池统一体 pool.candidate 的 %s"
                "（修复: %s）" % (detail, FIX_T3))
    with pytest.raises(ConfigError) as excinfo:
        make_graph(dsl=dsl)
    assert str(excinfo.value) == expected


@pytest.mark.parametrize("bad", ["abc", None], ids=["str", "none"])
def test_config_factory_invalid_alert_threshold(make_graph, bad):
    """【pool｜用例｜反｜R-F02-126】工厂参数反例：alert_threshold 非法整串拒绝。"""
    dsl = dsl_variant(CANDIDATE_ID, params={"alert_threshold": bad})
    with pytest.raises(ConfigError) as excinfo:
        make_graph(dsl=dsl)
    assert str(excinfo.value) == "池统一体参数非法: pool.candidate"


def test_config_silent_coercions(make_graph):
    """【pool｜用例｜合｜R-F02-126】静默强转记录：数值串/bool/截断被 int()/float() 接纳。"""
    dsl = dsl_variant(CANDIDATE_ID, params={
        "alert_threshold": "3", "leave_grace": "2.5", "expire_interval": "2"})
    graph = make_graph(dsl=dsl)
    body = graph.body(CANDIDATE_ID)
    assert body.alert_threshold == 3  # int("3") 静默强转
    assert body.leave_grace == 2.5  # float("2.5") 静默强转
    assert body.expire_interval == 2.0  # float("2") 静默强转
    dsl_bool = dsl_variant(CANDIDATE_ID, params={"alert_threshold": True})
    body_bool = make_graph(dsl=dsl_bool).body(CANDIDATE_ID)
    assert body_bool.alert_threshold == 1  # int(True)：bool 不在 T3 检查内
    dsl_frac = dsl_variant(CANDIDATE_ID, params={"alert_threshold": 2.9})
    body_frac = make_graph(dsl=dsl_frac).body(CANDIDATE_ID)
    assert body_frac.alert_threshold == 2  # int() 截断


# ---- 七、复跑等价 ----

def test_determinism_replay(make_graph):
    """【pool｜用例｜合｜R-F02-132】池角色是普通统一体：40 帧复跑 digest 等价。"""
    graph = make_graph()
    graph.run(40)
    assert graph.digest() == replay_digest(make_graph, BUSINESS_DSL, 40)
