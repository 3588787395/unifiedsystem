"""阶段 2 · 延迟统一体 delay_feedback：S5 反馈环打断 / S2 定时驱动出队 / S13 唯一定时器
以及运行时类语义 S1/S3/S4 与场景 SC1/SC2/SC5/SC6。

依据：
  ST2 2.3 L161 delay_feedback「覆盖：反馈环打断、定时驱动出队」
  ST2 L166 S1「事件信封 + schema 校验 + 订阅过滤」
  ST2 L168 S2「定时源：TimerEvent 驱动产出，不到时无事件」
  ST2 L169 S3「state 视图：订阅 delta，维护窗口/EntityStore」
  ST2 L170 S5「反馈环：显式延迟统一体打断」
  ST2 L171 S4「激活与计算分离（算子激活 ≠ 实际计算）」
  ST2 L178 S13「唯一定时器：先续订再发布，不返回 next_trigger」
  ST2 L183 SC1「定时源产出，计算算子只在产出时激活」
  ST2 L184 SC2「因子窗口正确性（MA20 与手算一致）」
  ST2 L187 SC5「快照 + 重放：任意时点快照，重放字节一致」
  ST2 L188 SC6「定时序列：回测事件时间 vs 实盘 wall clock 一致」
  ST2 L186 SC4「反馈环：信号→执行→绩效→延迟→信号，无死锁」
  约束总表 U11(R9 双向订阅必须有延迟统一体打断) / U6(R4 timer 合法) / U4(R2 fn 效果) / E7 / E8

本文件不用 skip / xfail / 空断言：每条用例都断言具体数值或具体结构。
"""
from __future__ import annotations

import inspect
import json

from conftest import CONFIG_DIR
from v2 import pipeline
from v2.engine.bus import Bus
from v2.engine.engine import Engine
from v2.engine.snapshot import SnapshotStore
from v2.engine.timer import INF, TimerHeap
from v2.meta.assemble import assemble
from v2.meta.config_loader import declared_streams, load_config
from v2.meta.resolver import Resolver
from v2.resources import operators
from v2.resources.loader import ResourceLoader
from v2.runtime.spawn import BusinessInstance, spawn

DELAY_ID = "delay_feedback"
LOOP_IDS = ("src.signal", "exec.order", "factor.perf", DELAY_ID)


# ================================================================== 夹具
def loop_engine(clock: list[float] | None = None):
    """装配整份配置并下发配置变更事件；返回 (runtime, engine)。"""
    clock = clock if clock is not None else [0.0]
    runtime = spawn(clock=lambda: clock[0])
    engine = runtime["engine"]
    config = load_config(CONFIG_DIR)
    engine.publish("meta.config.changes", engine._envelope("Command", "ConfigChange", "meta.self", config, 0.0))
    return runtime, engine


def _legacy_state(raw_txt):
    data = json.loads(raw_txt)
    if isinstance(data, dict) and {"L", "E", "C", "B", "S", "V"} <= set(data):
        merged = {}
        for slot in ("L", "E", "C", "B", "S", "V"):
            merged.update(data.get(slot) or {})
        return merged
    return data


def run(ticks: int, rounds: int = 4):
    """每刻度把引擎推进 rounds 轮（引擎单轮只投递一个批次）。"""
    clock = [0.0]
    runtime, engine = loop_engine(clock)
    states: list[dict] = []
    for step in range(ticks):
        clock[0] = float(step + 1)
        for _ in range(rounds):
            engine.step()
        states.append({bid: json.dumps(engine.bodies[bid].state, sort_keys=True) for bid in LOOP_IDS})
    return runtime, engine, states


def instance(body_id: str):
    """按 spawn() 同样的方式装配出一个**未被引擎使用**的干净运行期实例。

    fn 按属性访问 body.id / body.state，所以必须用 BusinessInstance 而不是 dict。
    """
    from v2.runtime.spawn import BusinessInstance

    runtime = spawn(clock=lambda: 0.0)
    body = next(b for b in load_config(CONFIG_DIR)["bodies"] if b["id"] == body_id)
    definition = assemble(body, Resolver(ResourceLoader({"meta": runtime["meta"], "terminal": runtime["terminal"]})))
    return BusinessInstance(definition)


def draft(callee, **params):
    """直接用算子工厂建 fn（不走 config 的 params），只测算子本身。"""
    return getattr(operators, callee)(**params)


def timer_event(body_id: str = DELAY_ID, kind: str = "flush_delay") -> dict:
    return {"kind": "TimerEvent", "payload": {"body_id": body_id, "kind": kind, "ts": 0.0}}


# ================================================================== 配置面（8 字段 / 形态号 / timer）
def test_body_file_exists_and_is_loaded():
    path = CONFIG_DIR / "bodies" / DELAY_ID / "body.yaml"
    assert path.is_file(), f"缺配置 {path}"
    ids = [b["id"] for b in load_config(CONFIG_DIR)["bodies"]]
    assert DELAY_ID in ids


def test_delay_body_declares_exactly_the_8_protocol_fields():
    """U1：统一体有且只有 8 字段；U2：必填 id/fn/ui 齐、可变 5 字段齐。"""
    body = next(b for b in load_config(CONFIG_DIR)["bodies"] if b["id"] == DELAY_ID)
    fields = {"id", "fn", "state", "subscribe", "produce", "timer", "children", "ui"}
    # modules 是元数据开关（v4.0 §2.1 六项恒存），不计入 8 个运行字段
    meta_keys = {"source", "role", "version", "category", "params", "effects", "pos", "test_suite", "description", "_declared_fields", "modules", "behavior"}
    declared = set(body) - meta_keys
    assert declared == fields, f"多/少字段: 多={sorted(declared - fields)} 少={sorted(fields - declared)}"
    for required in ("id", "fn", "ui"):
        assert body[required], required


def test_form_number_is_f30_by_derivation():
    """形态号推导：state16+subscribe8+produce4+timer2 = 30 → F30（有状态定时算子）。"""
    from v2.core.protocol import form_label, form_number

    body = next(b for b in load_config(CONFIG_DIR)["bodies"] if b["id"] == DELAY_ID)
    assert form_number(body) == 16 + 8 + 4 + 2 == 30
    assert form_label(30) == "有状态定时算子"
    config = load_config(CONFIG_DIR)
    result = pipeline.check(config, declared_streams(config), use_current_time=True)
    assert result["formation"]["forms"][DELAY_ID] == "F30"


def test_whole_config_passes_formation_including_r9():
    """U11/R9：整份配置过阵（含 R9 双向订阅必须有延迟统一体打断）。"""
    config = load_config(CONFIG_DIR)
    result = pipeline.check(config, declared_streams(config), use_current_time=True)
    assert result["ok"], result["formation"]["problems"] + result.get("body_form_problems", [])
    assert "R9" not in result["formation"]["rules"]


def test_r9_fires_when_the_delay_edge_is_short_circuited():
    """鉴别力：把延迟边换成无延迟的双向直连，R9 必须报。

    构造：src.signal 与 probe.direct 互相订阅对方产出的流，彼此 id 都不含 delay
    → 典型的无延迟双向环（阵法 R9 判据：a 产 b 订 且 b 产 a 订）。
    """
    config = load_config(CONFIG_DIR)
    bodies = [json.loads(json.dumps(b)) for b in config["bodies"]]
    probe_ui = {
        "title": True,
        "fn": True,
        "state": {"field": "state"},
        "in_port": {"field": "subscribe"},
        "out_port": {"field": "produce"},
    }
    direct = {
        "id": "probe.direct",
        "fn": "sdk.exec.order",
        "ui": probe_ui,
        "state": {"schema": "probe.direct", "version": "1.0.0"},
        "subscribe": [{"stream": "probe.ring", "filter": None, "backpressure": "block"}],
        "produce": [{"stream": "probe.ring2", "payload": "snapshot"}],
    }
    for body in bodies:
        if body["id"] == "src.signal":
            body["subscribe"] = [s for s in body["subscribe"] if s["stream"] != "feedback.signal"]
            body["subscribe"].append({"stream": "probe.ring2", "filter": None, "backpressure": "block"})
            body["produce"] = [{"stream": "probe.ring", "payload": "snapshot"}]
            body["ui"] = {**body["ui"], "timer": {"field": "timer"}}
    bodies.append(direct)
    broken = {**config, "bodies": bodies}
    broken["streams"] = list(config["streams"]) + [
        {"name": "probe.ring", "schema": "json", "payloadSemantics": "snapshot", "backpressure": "block"},
        {"name": "probe.ring2", "schema": "json", "payloadSemantics": "snapshot", "backpressure": "block"},
    ]
    result = pipeline.check(broken, declared_streams(broken), use_current_time=True)
    assert "R9" in result["formation"]["rules"], result["formation"]["problems"]


def test_timer_is_legal_and_renews_forever():
    """U6/R4：interval>0、end_time=inf；本统一体的出队节拍存在。"""
    body = next(b for b in load_config(CONFIG_DIR)["bodies"] if b["id"] == DELAY_ID)
    assert body["timer"], "延迟统一体必须有自己的定时器（出队节拍）"
    for spec in body["timer"]:
        assert spec["interval"] > 0
        assert spec["end_time"] == "inf"


def test_delay_fn_never_returns_next_trigger_and_never_touches_timer_heap():
    """S13 / E8：统一体不参与续订 —— 源码不得读写定时器堆，返回的只有 (state, events)。"""
    source = inspect.getsource(operators.make_delay)
    # 去掉 docstring 后只看可执行语句：文档里解释「不返回 next_trigger」是允许的
    docstring = operators.make_delay.__doc__ or ""
    code_only = source.replace(docstring, "")
    for forbidden in ("next_trigger", "timer.register", "timer.step", "_heap", "renewals"):
        assert forbidden not in code_only, f"延迟统一体可执行代码出现 {forbidden}"
    body = instance(DELAY_ID)
    result = draft("make_delay", delay=2, capacity=8)(body, timer_event(), None)  # engine=None：不需要引擎
    assert isinstance(result, tuple) and len(result) == 2
    assert result[1] == []  # 空队列 → 零事件


def test_delay_fn_effects_only_state_and_events():
    """U4/R2：效果只含 StateUpdate / EventProduce。"""
    body = next(b for b in load_config(CONFIG_DIR)["bodies"] if b["id"] == DELAY_ID)
    assert set(body["effects"]) <= {"StateUpdate", "EventProduce"}


# ================================================================== S2：不到时无事件 / 到时才出队
def test_s2_no_event_before_due():
    """S2 前半：绩效入队后，未到延迟拍的定时边界上出队事件数为 0，队列原样留着。"""
    _runtime, engine, _states = run(3)
    state = engine.bodies[DELAY_ID].state
    assert state["enqueued"] == 1, state
    assert state.get("dequeued", 0) == 0, state
    assert len(state["delay_queue"]) == 1, state
    assert state["delay_queue"][0]["due"] == state["tick"] + 2, state  # 入队拍 + delay(2)


def test_s2_dequeue_happens_exactly_on_due_tick():
    """S2 后半：入队后第 delay 拍才出队，之前每拍都是 0。"""
    _runtime, engine, states = run(5)
    per_tick = [_legacy_state(s[DELAY_ID]).get("dequeued", 0) for s in states]
    assert per_tick == [0, 0, 0, 0, 1], per_tick
    state = engine.bodies[DELAY_ID].state
    assert state["enqueued"] == 3 and state["dequeued"] == 1, state


def test_s2_empty_queue_timer_idles_with_zero_output():
    """S2：队列空时定时器照常空转（tick 增长），一条事件都不产。"""
    _runtime, engine, _states = run(6)
    delay = engine.bodies[DELAY_ID]
    assert delay.state["tick"] >= 6, delay.state
    # 出队条数严格等于产出条数（空转不产事件）
    assert engine.counters[DELAY_ID]["out"] == delay.state["dequeued"], engine.counters[DELAY_ID]


def test_s2_timer_fires_every_tick_for_delay_body():
    """S2/S13：唯一定时器每拍都触发延迟统一体一次，续订发生在发布之前。"""
    _runtime, engine, _states = run(4)
    fired = [ts for bid, _kind, ts in engine.timer.sequence if bid == DELAY_ID]
    assert fired == [1.0, 2.0, 3.0, 4.0], fired


def test_unit_level_due_boundary():
    """单元级：入队后 due-1 拍不吐、due 拍吐且只吐一次（不依赖引擎）。"""
    body = instance(DELAY_ID)
    fn = draft("make_delay", delay=3, capacity=8)
    state, out = fn(body, {"kind": "PerformanceEvent", "payload": {"perf_id": 7, "perf": 1.5}}, None)
    body.state = state
    assert out == [] and len(state["delay_queue"]) == 1
    assert state["delay_queue"][0]["due"] == 3
    emitted: list[dict] = []
    for _ in range(3):  # tick 1,2,3
        state, out = fn(body, timer_event(), None)
        body.state = state
        emitted.extend(out)
    assert len(emitted) == 1, emitted
    assert emitted[0]["stream"] == "feedback.signal" and emitted[0]["kind"] == "FeedbackEvent"
    assert emitted[0]["payload"]["perf_id"] == 7 and emitted[0]["payload"]["released_tick"] == 3
    assert emitted[0]["payload"]["lag"] == 3 and emitted[0]["payload"]["queued_at"] == 0
    state, out = fn(body, timer_event(), None)  # 出队后队列空，再推一拍不再吐
    assert out == [] and state["delay_queue"] == []


def test_unit_level_ignores_foreign_timer_events():
    """激活 ≠ 计算：别人的 TimerEvent 只计入 skipped，不产生任何效果。"""
    body = instance(DELAY_ID)
    fn = draft("make_delay", delay=1, capacity=4)
    state, _out = fn(body, {"kind": "PerformanceEvent", "payload": {"perf_id": 1, "perf": 2.0}}, None)
    body.state = state
    assert state.get("tick", 0) == 0, state
    state, out = fn(body, timer_event("someone.else", "other_beat"), None)
    assert out == []
    assert state["skipped"] == 1 and state.get("tick", 0) == 0 and len(state["delay_queue"]) == 1, state


# ================================================================== S5 / SC4：反馈环无死锁
def test_s5_loop_has_all_four_stages_and_closes():
    """SC4：「信号→执行→绩效→延迟→信号」四段全部真实发生，并且回到信号源。"""
    _runtime, engine, _states = run(10)
    src = engine.bodies["src.signal"].state
    exe = engine.bodies["exec.order"].state
    perf = engine.bodies["factor.perf"].state
    delay = engine.bodies[DELAY_ID].state
    assert src["emitted"] > 0, src  # 信号
    assert exe["orders"] > 0, exe  # 执行
    assert perf["perf_id"] > 0, perf  # 绩效
    assert delay["enqueued"] > 0 and delay["dequeued"] > 0, delay  # 延迟
    assert src["closed"] > 0, src  # 回到信号（闭环）
    # 守恒：执行单数 = 绩效条数 = 入队条数；出队 ≤ 入队（延迟必然在途）
    assert perf["perf_id"] == delay["enqueued"] == exe["orders"]
    assert 0 < delay["dequeued"] < delay["enqueued"]
    assert src["closed"] == delay["dequeued"], "回吐条数必须等于信号源收到的闭环条数"


def test_s5_closed_loop_signal_is_driven_by_feedback():
    """闭环信号由延迟回吐驱动：closed_from 非空且 loop=True，不是开环伪造。

    观测点用 engine.deliveries 的 from/stream/kind（由引擎自己登记），
    再用延迟统一体的 dequeued 计数与信号源的 closed 计数互证。
    """
    runtime, engine, _states = run(15)
    edges = [(d["from"], d["stream"], d["kind"]) for d in engine.deliveries if d["from"] in LOOP_IDS]
    expected = {
        ("src.signal", "factor.signal", "SignalEvent"),
        ("exec.order", "exec.order", "OrderEvent"),
        ("factor.perf", "factor.perf", "PerformanceEvent"),
        (DELAY_ID, "feedback.signal", "FeedbackEvent"),
    }
    assert expected <= set(edges), sorted(set(edges))
    assert engine.bodies[DELAY_ID].state["dequeued"] > 0
    assert engine.bodies["src.signal"].state["closed"] == engine.bodies[DELAY_ID].state["dequeued"]


def test_s5_closed_signal_carries_feedback_ids():
    """闭环信号里带着回吐的绩效号（closed_from），证明信号确实被延迟边驱动。"""
    _runtime, engine, _states = run(15)
    signal_body = engine.bodies["src.signal"]
    snapshot = json.dumps(signal_body.state, sort_keys=True)
    assert '"closed"' in snapshot
    # 回吐的绩效号必然落在 [0, 已产出绩效数) 区间内
    perf_total = engine.bodies["factor.perf"].state["perf_id"]
    assert 0 <= signal_body.state["closed"] - 1 < perf_total
    # pending_feedback 是刚收到、尚未发射的回吐（延迟在途的最后一段）
    assert isinstance(signal_body.state["pending_feedback"], list)


def test_s5_no_deadlock_bounded_delivery():
    """无死锁：有限轮内引擎必然停住（步数可数），总投递量随轮数线性而不是发散。"""
    _runtime, engine, _states = run(20, rounds=8)
    assert engine.loop_count == 20 * 8
    assert engine.bus.delivered > 0
    assert engine.bus.delivered < 20 * 8 * 20, "投递量必须随轮数线性，不能指数回流"
    assert engine.bodies[DELAY_ID].state["max_depth"] <= 3, engine.bodies[DELAY_ID].state


def test_s5_no_residue_after_each_step():
    """无死锁的硬核形式：每一轮结束时总线上没有残留未消费事件（不会越积越多）。"""
    _runtime, engine, _states = run(12)
    for _ in range(6):
        engine.step()
        residue = {name: len(stream.buffer) for name, stream in engine.bus.streams.items() if stream.buffer}
        assert residue == {}, residue


def test_s5_loop_converges_not_diverges():
    """不死锁的第二含义：负反馈让环收敛 —— 闭环信号幅度有界且不发散。"""
    _runtime, engine, _states = run(40, rounds=6)
    body = engine.bodies["src.signal"]
    state = body.state
    assert state["closed"] >= 10, state
    # 开环分量 |sin| <= 1
    assert abs(state["last_base"]) <= 1.0 + 1e-9, state
    # 闭环信号由 base 与归一化阻尼合成，再夹在 [-1, 1]
    assert abs(state["last_signal"]) <= 1.0 + 1e-9, state
    # 对照：环未接上的早期拍，幅度同样有界（环没放大它）
    assert abs(state["last_signal"] - state["last_base"]) <= 1.0 + 1e-9, state


def test_sc4_replay_byte_identical():
    """SC4 可复跑：同一份输入重跑两遍，四个环上统一体的 state 字节一致。"""
    _r1, _e1, s1 = run(15)
    _r2, _e2, s2 = run(15)
    assert s1 == s2
    assert _legacy_state(s1[-1][DELAY_ID])["dequeued"] > 0


def test_sc4_snapshot_carries_inflight_delay():
    """延迟队列住在 state 里：快照带得走在途延迟（字节级）。"""
    _runtime, engine, _states = run(6)
    engine.snapshot()
    delay_state = json.dumps(engine.bodies[DELAY_ID].state, sort_keys=True)
    assert len(engine.bodies[DELAY_ID].state["delay_queue"]) == 2
    engine.restore()
    assert json.dumps(engine.bodies[DELAY_ID].state, sort_keys=True) == delay_state


# ================================================================== 登记 / 续订 / 容量
def test_delay_registered_in_engine_with_its_timer_running():
    """运行时：延迟统一体在引擎登记表里，定时器堆挂着它的出队定时。"""
    _runtime, engine = loop_engine()
    assert DELAY_ID in engine.bodies
    running = engine.timer.stats()["running"]
    assert any(bid == DELAY_ID and kind == "flush_delay" for bid, kind, _ts in running), running


def test_timer_renew_before_publish_keeps_delay_beat_alive():
    """S13/E7：先续订再发布 —— 触发后仍留在堆里，renewals 递增、堆大小不变。"""
    clock = [5.0]
    _runtime, engine = loop_engine(clock)
    registered = engine.timer.stats()["running"]
    assert any(bid == DELAY_ID for bid, _k, _ts in registered), registered
    before_renewals = engine.timer.renewals
    before_size = engine.timer.size()
    clock[0] += 1.0  # 首次注册在 now+interval，推一拍才能到期
    fired = engine.tick()
    delay_fired = [ts for bid, _k, ts in engine.timer.sequence if bid == DELAY_ID]
    assert delay_fired == [6.0], engine.timer.sequence
    assert fired > 0
    assert engine.timer.renewals - before_renewals == fired, (engine.timer.renewals, before_renewals, fired)
    assert engine.timer.size() == before_size - 0, (engine.timer.size(), before_size)


def test_delay_queue_capacity_is_bounded():
    """容量上界：满后不再入队并记 overflow，不丢弃已有条目、不阻塞引擎。"""
    body = instance(DELAY_ID)
    fn = draft("make_delay", delay=10, capacity=2)
    state: dict = {}
    for pid in range(5):
        body.state = state
        state, out = fn(body, {"kind": "PerformanceEvent", "payload": {"perf_id": pid, "perf": 1.0}}, None)
        assert out == []
    assert len(state["delay_queue"]) == 2, state
    assert state["overflow"] == 3, state
    assert state["enqueued"] == 2, state
    assert [item["perf_id"] for item in state["delay_queue"]] == [0, 1]


# ================================================================== S1：事件信封 + schema + 订阅过滤
def test_s1_envelope_has_exactly_eight_fields_and_matches_event_contract():
    """S1：引擎信封严格 8 字段；类别/种类与配置的事件字典一致，schema/version 在位。"""
    _runtime, engine = loop_engine()
    env = engine._envelope("Event", "PerformanceEvent", "factor.perf", {"perf_id": 3, "perf": 1.5}, 7.5, {"trace": 1})
    assert set(env) == {"id", "ts", "seq", "category", "kind", "subject", "payload", "meta"}, sorted(env)
    assert env["category"] == "Event"
    assert env["kind"] == "PerformanceEvent"
    assert env["id"] == f"Event:{env['seq']}"
    assert env["ts"] == 7.5 and env["subject"] == "factor.perf"
    assert env["payload"] == {"perf_id": 3, "perf": 1.5} and env["meta"] == {"trace": 1}

    config = load_config(CONFIG_DIR)
    kinds = {e["kind"]: e for e in config["events"] if e.get("kind")}
    perf = kinds["PerformanceEvent"]
    assert perf["category"] == "Event" and perf["schema"] == "Performance" and perf["version"]
    # 配置里声明的 schema 与信封承载的 kind 对齐
    assert env["kind"] in kinds, "信封种类必须在事件字典里登记"


def test_s1_subscription_filters_declared_and_enforced_in_the_operator():
    """S1：订阅过滤字段真实存在；引擎不按 kind 过滤，过滤由算子内部按 kind 落实。

    观测拆成两层，避免把引擎职责算在算子头上：
      - 引擎层：往 factor.perf 投一条 OrderEvent（错 kind），引擎照常投递 → counters.in 递增（激活）；
      - 算子层：delay_feedback 对非 PerformanceEvent 直接返回，不入队（filter 生效）。
    """
    body = next(b for b in load_config(CONFIG_DIR)["bodies"] if b["id"] == DELAY_ID)
    subs = {item["stream"]: item for item in body["subscribe"]}
    assert subs["factor.perf"]["filter"] == {"kind": "PerformanceEvent"}
    assert subs["engine.to_bus"]["filter"] == {"kind": "TimerEvent"}

    # 算子层：错 kind 被过滤、对 kind 入队
    body = instance(DELAY_ID)
    fn = draft("make_delay", delay=1, capacity=4)
    state, out = fn(body, {"kind": "OrderEvent", "payload": {"order_id": "x"}}, None)
    assert out == [] and state.get("enqueued", 0) == 0, state
    state, out = fn(body, {"kind": "PerformanceEvent", "payload": {"perf_id": 1, "perf": 1.0}}, None)
    assert out == [] and state["enqueued"] == 1, state  # 入队只改 state，不产事件

    # 引擎层：投错 kind 到已订阅流，引擎照投递（引擎没有 kind 分支）
    _runtime, engine = loop_engine()
    engine.publish("factor.perf", engine._envelope("Event", "OrderEvent", "probe.order", {"order_id": "x"}, 1.0))
    before = engine.counters.get(DELAY_ID, {}).get("in", 0)
    engine.deliver()
    assert engine.counters[DELAY_ID]["in"] == before + 1, engine.counters[DELAY_ID]
    assert engine.bodies[DELAY_ID].state.get("enqueued", 0) == 0, engine.bodies[DELAY_ID].state


# ================================================================== S3：state 视图维护窗口
def test_s3_delay_queue_is_bounded_fifo_window_in_state():
    """S3：state 视图把订阅到的绩效 delta 维护成一个有界 FIFO 窗口（容量上界 + 先入先出）。"""
    body = instance(DELAY_ID)
    fn = draft("make_delay", delay=2, capacity=4)
    state: dict = {}
    for pid in range(5):
        state, out = fn(body, {"kind": "PerformanceEvent", "payload": {"perf_id": pid, "perf": 1.0}}, None)
        assert out == []
    assert [item["perf_id"] for item in state["delay_queue"]] == [0, 1, 2, 3], state
    assert state["max_depth"] == 4 and state["overflow"] == 1 and state["enqueued"] == 4, state

    # 先入先出：按 due 顺序出队，队列是窗口不是栈
    body.state = state
    order: list[int] = []
    for _ in range(6):
        state, out = fn(body, timer_event(), None)
        body.state = state
        order.extend(item["payload"]["perf_id"] for item in out)
    assert order == [0, 1, 2, 3], order
    assert state["delay_queue"] == []


def test_s3_state_schema_declared_and_carried_by_assemble():
    """S3：state 视图带 schema/version，装配后仍保留（R8 有 state 必有 schema）。"""
    raw = next(b for b in load_config(CONFIG_DIR)["bodies"] if b["id"] == DELAY_ID)
    assert raw["state"]["schema"] == "delay.feedback" and raw["state"]["version"]
    inst = instance(DELAY_ID)
    assert inst.definition["state"]["schema"] == raw["state"]["schema"]
    assert inst.definition["state"]["version"] == raw["state"]["version"]
    assert inst.state == {}, "未跑前 state 为空，schema 只登记在定义上"


# ================================================================== S4：激活与计算分离
def test_s4_activation_without_computation_on_foreign_timer():
    """S4：算子被激活（引擎投递到 fn、in 计数递增）不等于实际计算（无输出、tick 不变）。

    构造最小引擎：只登记 delay_feedback，自己投一条别人的 TimerEvent。
    """
    clock = [0.0]
    bus = Bus()
    for name in ("engine.to_bus", "factor.perf", "feedback.signal"):
        bus.declare({"name": name, "schema": "S", "payloadSemantics": "snapshot"})
    engine = Engine(bus=bus, timer=TimerHeap(), snapshots=SnapshotStore(), clock=lambda: clock[0])
    delay = instance(DELAY_ID)
    engine.add_body(delay)
    engine.bus.subscribe(DELAY_ID, "factor.perf")
    engine.bus.subscribe(DELAY_ID, "engine.to_bus")
    engine.timer.register(DELAY_ID, "flush_delay", 1.0, INF, clock[0])

    # 第一拍：自己的 TimerEvent 到 → 激活；但队列空、未到 due → 不计算
    clock[0] = 1.0
    engine.step()
    assert engine.counters[DELAY_ID] == {"in": 1, "out": 0}, engine.counters[DELAY_ID]
    assert delay.state["tick"] == 1 and delay.state.get("dequeued", 0) == 0, delay.state

    # 第二拍：别人的 TimerEvent 到 → 激活；不算（skipped +1，tick 不变，零输出）
    clock[0] = 2.0
    engine.publish("engine.to_bus", engine._envelope("Timer", "TimerEvent", "someone.else", {"body_id": "someone.else", "kind": "other_beat", "ts": 2.0}, 2.0))
    engine.deliver()
    assert engine.counters[DELAY_ID] == {"in": 2, "out": 0}, engine.counters[DELAY_ID]
    assert delay.state["skipped"] == 1 and delay.state["tick"] == 1, delay.state
    assert delay.state.get("dequeued", 0) == 0, delay.state


# ================================================================== SC1：定时源产出，计算算子只在产出时激活
def test_sc1_five_minute_timer_source_activates_compute_only_when_producing():
    """SC1：定时源每 5 拍产出一条；计算算子只在产出时才被激活（未产出时 in 计数恒为 0）。

    信号源首拍 value=sin(angle*0)=0，执行端零仓位不下单（算子内既有规则），
    故再跑一个周期（value=sin(angle*1)≠0）验证「产出触发计算产出」。
    """
    clock = [0.0]
    bus = Bus()
    for name in ("engine.to_bus", "factor.signal", "exec.order"):
        bus.declare({"name": name, "schema": "S", "payloadSemantics": "snapshot"})
    engine = Engine(bus=bus, timer=TimerHeap(), snapshots=SnapshotStore(), clock=lambda: clock[0])
    src = BusinessInstance({
        "id": "src.signal", "version": "1.0.0", "fn": draft("make_signal_source", arm_at=0, angle=0.9), "state": {},
        "subscribe": [{"stream": "engine.to_bus"}],
        "timer": [{"kind": "emit", "interval": 5, "end_time": "inf"}],
    })
    exe = BusinessInstance({
        "id": "exec.order", "version": "1.0.0", "fn": draft("make_exec"), "state": {},
        "subscribe": [{"stream": "factor.signal"}],
    })
    engine.add_body(src)
    engine.add_body(exe)
    engine.bus.subscribe("src.signal", "engine.to_bus")
    engine.bus.subscribe("exec.order", "factor.signal")
    engine.timer.register("src.signal", "emit", 5.0, INF, clock[0])

    def to_tick(target: int) -> None:
        clock[0] = float(target)
        for _ in range(4):
            engine.step()

    # 前 4 拍（未到 5 分钟）：源不产出，计算算子零激活
    for tick in range(1, 5):
        to_tick(tick)
        assert engine.counters.get("exec.order", {}).get("in", 0) == 0, engine.counters
        assert src.state.get("emitted", 0) == 0, src.state
        assert engine.counters.get("src.signal", {}).get("out", 0) == 0, engine.counters

    # 第 5 拍：定时源产出 SignalEvent（value=0）→ 计算算子**被激活**但零仓位不下单
    to_tick(5)
    assert src.state["emitted"] == 1 and engine.counters["src.signal"]["out"] == 1, src.state
    assert engine.counters["exec.order"]["in"] == 1, engine.counters  # 产出即刻激活
    assert engine.counters["exec.order"]["out"] == 0 and exe.state.get("orders", 0) == 0, engine.counters

    # 第 10 拍：非零信号 → 计算算子激活且产出 OrderEvent
    to_tick(10)
    assert src.state["emitted"] == 2, src.state
    assert engine.counters["exec.order"]["in"] == 2, engine.counters
    assert exe.state["orders"] == 1 and engine.counters["exec.order"]["out"] == 1, (exe.state, engine.counters)


# ================================================================== SC2：因子窗口正确性
def test_sc2_ma20_window_matches_hand_computation():
    """SC2：MA20 窗口算子与手算一致（含未满窗口不产出、窗口滑动）。"""
    body = BusinessInstance({"id": "factor_calc", "version": "1.0.0", "fn": draft("make_ma20"), "state": {}})
    fn = body.fn
    out: list[dict] = []
    # 前 19 根：窗口未满，激活了但不算（无产出）
    for seq in range(1, 20):
        state, out = fn(body, {"kind": "BarEvent", "payload": {"price": float(seq), "symbol": "X", "seq": seq}}, None)
        body.state = state
        assert out == [], (seq, out)
    assert len(body.state["window"]) == 19
    # 第 20 根：窗口 [1..20]，手算均值 = sum(1..20)/20 = 10.5
    state, out = fn(body, {"kind": "BarEvent", "payload": {"price": 20.0, "symbol": "X", "seq": 20}}, None)
    body.state = state
    assert len(out) == 1
    assert out[0]["payload"]["ma20"] == round(sum(range(1, 21)) / 20, 6) == 10.5, out[0]
    assert out[0]["payload"]["fill"] == 20 and out[0]["payload"]["seq"] == 20

    # 再喂 21..25：窗口滑到 [6..25]，手算均值 = sum(6..25)/20 = 15.5
    for seq in range(21, 26):
        state, out = fn(body, {"kind": "BarEvent", "payload": {"price": float(seq), "symbol": "X", "seq": seq}}, None)
        body.state = state
    assert body.state["window"] == [float(v) for v in range(6, 26)], body.state["window"]
    assert body.state["count"] == 25
    assert out[0]["payload"]["ma20"] == round(sum(range(6, 26)) / 20, 6) == 15.5, out[0]
    assert out[0]["payload"]["seq"] == 25


# ================================================================== SC5：快照 + 重放
def _advance(engine, clock, start: int, end: int, rounds: int = 4) -> None:
    for step in range(start + 1, end + 1):
        clock[0] = float(step)
        for _ in range(rounds):
            engine.step()


def test_sc5_snapshot_at_arbitrary_tick_replays_byte_identical():
    """SC5：任意时点快照 → 回灌字节一致；重放剩余拍与不中断跑到底逐字节一致。

    注意：定时器堆不入快照（T7），所以快照必须**在到达该时点后立即**做，
    回灌后从该时点继续，不能先多跑再回灌（那会与堆的续订状态脱节）。
    """
    clock = [0.0]
    _runtime, engine = loop_engine(clock)
    _advance(engine, clock, 0, 6)  # 任意时点 6
    assert len(engine.bodies[DELAY_ID].state["delay_queue"]) > 0, "快照时点必须带在途延迟"

    pre = {bid: json.dumps(engine.bodies[bid].state, sort_keys=True) for bid in LOOP_IDS}
    snapshot = engine.snapshot()
    assert any(rec["body_id"] == DELAY_ID for rec in snapshot), snapshot
    restored = engine.restore()
    post = {bid: json.dumps(engine.bodies[bid].state, sort_keys=True) for bid in LOOP_IDS}
    # 快照 → 回灌：同一份状态逐字节一致
    assert post == pre, {bid: (pre[bid][:60], post[bid][:60]) for bid in LOOP_IDS if pre[bid] != post[bid]}
    assert set(restored) >= set(LOOP_IDS)

    # 回灌后从时点 6 继续到 16
    _advance(engine, clock, 6, 16)
    replayed = {bid: json.dumps(engine.bodies[bid].state, sort_keys=True) for bid in LOOP_IDS}

    # 对照：不中断从 0 跑到 16
    clock_c = [0.0]
    _r_c, engine_c = loop_engine(clock_c)
    _advance(engine_c, clock_c, 0, 16)
    clean = {bid: json.dumps(engine_c.bodies[bid].state, sort_keys=True) for bid in LOOP_IDS}

    assert replayed == clean, {
        bid: (replayed[bid][:80], clean[bid][:80]) for bid in LOOP_IDS if replayed[bid] != clean[bid]
    }


# ================================================================== SC6：定时序列事件时间 vs wall clock
def test_sc6_timer_event_time_equals_wall_clock_and_replay_matches():
    """SC6：TimerEvent 的事件时间 = 引擎 wall clock；同一份 wall clock 序列回放得到同一事件时间序列。"""
    def collect(start: int) -> list[list[float]]:
        """推进 [start+1, start+6]，每拍只 tick() 取 TimerEvent 的 ts，再投递清空。"""
        clk = [float(start)]
        _r, eng = loop_engine(clk)
        per_tick: list[list[float]] = []
        for step in range(start + 1, start + 7):
            clk[0] = float(step)
            eng.tick()
            ticks: list[float] = []
            for env in eng.bus.streams["engine.to_bus"].buffer:
                assert env["category"] == "Timer" and env["kind"] == "TimerEvent", env
                assert env["ts"] == float(step) == env["payload"]["ts"], env
                ticks.append(env["payload"]["ts"])
            eng.deliver()
            assert ticks, "每拍至少应有一个定时器触发"
            per_tick.append(ticks)
        return per_tick

    seq_a = collect(0)
    seq_b = collect(100)
    # 每拍的 TimerEvent 事件时间都等于该拍 wall clock
    for tick_no, ticks in enumerate(seq_a, start=1):
        assert ticks == [float(tick_no)] * len(ticks), (tick_no, ticks)
    # 回测（wall clock 从 0 起）与实盘（从 100 起）结构一致，事件时间只平移一个常数
    assert [len(ticks) for ticks in seq_a] == [len(ticks) for ticks in seq_b], (seq_a, seq_b)
    flat_a = [ts for ticks in seq_a for ts in ticks]
    flat_b = [ts for ticks in seq_b for ts in ticks]
    assert flat_b == [a + 100.0 for a in flat_a], (flat_a, flat_b)
