"""v17.0 §4.3 异常标红规则（六条 + 两个严重度）—— U10/U11/U12/U13。

文档原文（v17.0 L190–204）：
  1 输入>0 且 输出=0 持续 3s   错误  红框「有输入无输出」
  2 定时在跑 但 输入=0         警告  黄框「定时空转」
  3 输出>0 但 下游无输入        错误  连线标红「流断开」
  4 state 快照缺失             错误  红框「state 未初始化」
  5 测试失败                   错误  测试点变红
  6 定时倒计时超期             警告  黄框「定时延迟」

本测试逐条验证：每条都由对应条件单独触发，且**互不连坐**；
严重度按文档分错误/警告；判据 1 必须有时间维度（此刻 out=0 不等于异常）。
"""
from __future__ import annotations

import pytest

from v2.cli import (
    ERROR_RULES,
    IN_NO_OUT_HOLD,
    RULE_NAMES,
    SEVERITY_ERROR,
    SEVERITY_WARN,
    WARN_RULES,
    _anomaly_of,
    _rule_name,
)
from v2.runtime.spawn import build_engine


class _Body:
    def __init__(self, definition, state=None):
        self.definition = definition
        self.state = state if state is not None else {"x": 1}
        self.id = definition["id"]
        self.version = "1.0.0"


def _def(bid="probe", produce=("out.s",), subscribe=("in.s",), timer=(), state=True, children=None):
    d = {"id": bid, "fn": "f", "ui": {"title": True}}
    if subscribe:
        d["subscribe"] = {"streams": [{"stream": s} for s in subscribe]}
    if produce:
        d["produce"] = {"streams": [{"stream": s} for s in produce]}
    if timer:
        d["timer"] = {"specs": [{"kind": k, "interval": i} for k, i in timer]}
    if state:
        d["state"] = {"schema": "s", "version": "1.0.0"}
    if children:
        d["children"] = children
    return d


def _engine(defs, subs=(), streams=("in.s", "out.s"), timer=(), clock=None):
    engine = build_engine(
        [{"name": s, "schema": "x", "payloadSemantics": "snapshot", "backpressure": "block"} for s in streams],
        clock=clock or (lambda: 0.0),
    )
    for d in defs:
        engine.add_body(_Body(d))
    for subscriber, stream in subs:
        engine.bus.subscribe(subscriber, stream)
    for body_id, kind, interval in timer:
        engine.timer.register(body_id, kind, interval, float("inf"), 0.0)
    return engine


def _set(engine, bid, inn=0, out=0):
    engine.counters[bid] = {"in": inn, "out": out}


# ---------------------------------------------------------------- 判据 1：3s 时间维度
def test_rule1_does_not_fire_before_3s():
    """立刻 out=0 不是异常 —— 文档要求**持续 3s**。这是时间维度的核心断言。"""
    d = _def()
    e = _engine([d])
    _set(e, "probe", inn=5, out=0)
    watch: dict = {}
    assert _anomaly_of("probe", e.bodies["probe"], e, 0.0, watch) is None
    assert _anomaly_of("probe", e.bodies["probe"], e, IN_NO_OUT_HOLD - 0.5, watch) is None


def test_rule1_fires_after_3s():
    d = _def()
    e = _engine([d])
    _set(e, "probe", inn=5, out=0)
    watch: dict = {}
    _anomaly_of("probe", e.bodies["probe"], e, 0.0, watch)
    a = _anomaly_of("probe", e.bodies["probe"], e, IN_NO_OUT_HOLD + 0.1, watch)
    assert a is not None and a["rules"][_rule_name(1)] is True
    assert a["severity"] == SEVERITY_ERROR
    assert "持续" in a["message"]


def test_rule1_counter_resets_when_output_appears():
    """中途恢复产出 → 计时归零，不残留。"""
    d = _def()
    e = _engine([d], subs=[("sink", "out.s")], streams=("in.s", "out.s"))
    e.add_body(_Body(_def("sink", produce=(), subscribe=("out.s",))))
    _set(e, "probe", inn=5, out=0)
    watch: dict = {}
    _anomaly_of("probe", e.bodies["probe"], e, 0.0, watch)
    _set(e, "probe", inn=6, out=1)
    assert _anomaly_of("probe", e.bodies["probe"], e, 2.0, watch) is None
    _set(e, "probe", inn=7, out=0)
    assert _anomaly_of("probe", e.bodies["probe"], e, 4.0, watch) is None  # 重新从 4.0 起算


def test_rule1_skipped_for_pure_sink_no_output_capability():
    """纯汇（无 produce）没有输出能力：out=0 是定义，不是异常（同 U11 的假红点稀释）。"""
    d = _def(produce=())
    e = _engine([d], subs=[("probe", "in.s")], streams=("in.s",))
    _set(e, "probe", inn=99, out=0)
    assert _anomaly_of("probe", e.bodies["probe"], e, 10.0, {}) is None


# ---------------------------------------------------------------- 判据 3：必须有输出
def test_rule3_requires_output_gt_zero():
    """从未产出过的流不报断流（文档条件「输出 > 0」）—— 这正是 meta.self 假红点的根因。"""
    d = _def(produce=("orphan.s",))
    e = _engine([d], streams=("in.s", "orphan.s"))
    _set(e, "probe", inn=9, out=1)  # 有输出，但 orphan.s 无订阅者
    assert _anomaly_of("probe", e.bodies["probe"], e, 1.0, {})["rules"][_rule_name(3)] is True
    _set(e, "probe", inn=9, out=0)  # 无输出 → 不报断流
    a = _anomaly_of("probe", e.bodies["probe"], e, 1.0, {})
    assert a is None or a["rules"][_rule_name(3)] is False


def test_rule3_not_fired_when_subscriber_exists():
    d = _def()
    e = _engine([d], subs=[("sink", "out.s")])
    e.add_body(_Body(_def("sink", produce=(), subscribe=("out.s",))))
    _set(e, "probe", inn=3, out=4)
    a = _anomaly_of("probe", e.bodies["probe"], e, 1.0, {})
    assert a is None or a["rules"][_rule_name(3)] is False


# ---------------------------------------------------------------- 判据 2：定时空转（警告）
def test_rule2_timer_running_but_no_input_is_warning():
    d = _def(timer=(("tick", 1),))
    e = _engine([d], streams=("in.s", "out.s", "engine.to_bus"), timer=[("probe", "tick", 1.0)])
    _set(e, "probe", inn=0, out=0)
    watch: dict = {}
    _anomaly_of("probe", e.bodies["probe"], e, 0.0, watch)  # 空转起点
    assert _anomaly_of("probe", e.bodies["probe"], e, 1.0, watch) is None  # 未满 3s 不报
    a = _anomaly_of("probe", e.bodies["probe"], e, 5.0, watch)  # 空转已持续 5s
    assert a["rules"][_rule_name(2)] is True
    assert a["severity"] == SEVERITY_WARN
    assert "定时空转" in " ".join(k for k, v in a["rules"].items() if v)


def test_rule2_needs_timer_actually_in_heap():
    """配了 timer 但定时器堆里没有它 → 「定时在跑」不成立，不报空转。

    这条必须让**输入=0 且持续足够久**，才能真正把「定时器在跑」这个前置
    与「输入=0」分开检验；否则去掉前置也照样绿（对抗自检 #04 抓到过）。
    """
    d = _def(timer=(("tick", 1),), produce=(), subscribe=())
    e = _engine([d], timer=[])  # 堆里没有 probe 的定时
    _set(e, "probe", inn=0, out=0)
    watch: dict = {}
    _anomaly_of("probe", e.bodies["probe"], e, 0.0, watch)
    assert _anomaly_of("probe", e.bodies["probe"], e, 10.0, watch) is None


# ---------------------------------------------------------------- 判据 4：state 未初始化
def test_rule4_empty_state_fires():
    d = _def(produce=(), subscribe=())
    e = _engine([d])
    e.bodies["probe"].state = {}
    a = _anomaly_of("probe", e.bodies["probe"], e, 1.0, {})
    assert a["rules"][_rule_name(4)] is True and a["severity"] == SEVERITY_ERROR


def test_rule4_not_fired_without_state_field():
    d = _def(state=False, produce=(), subscribe=())
    e = _engine([d])
    e.bodies["probe"].state = {}
    assert _anomaly_of("probe", e.bodies["probe"], e, 1.0, {}) is None


# ---------------------------------------------------------------- 判据 5：测试失败
def test_rule5_reads_real_c3_evidence():
    d = _def(produce=(), subscribe=())
    e = _engine([d])
    meta = _Body({"id": "meta.self", "fn": "m", "ui": {"title": True}}, state={"证据": {"probe": {"six": {"C3_测试通过": False}}}})
    e.add_body(meta)
    a = _anomaly_of("probe", e.bodies["probe"], e, 1.0, {})
    assert a["rules"][_rule_name(5)] is True and a["severity"] == SEVERITY_ERROR


def test_rule5_absent_when_tests_pass():
    d = _def(produce=(), subscribe=())
    e = _engine([d])
    meta = _Body({"id": "meta.self", "fn": "m", "ui": {"title": True}}, state={"证据": {"probe": {"six": {"C3_测试通过": True}}}})
    e.add_body(meta)
    assert _anomaly_of("probe", e.bodies["probe"], e, 1.0, {}) is None


# ---------------------------------------------------------------- 判据 6：定时延迟（警告）
def test_rule6_overdue_timer_is_warning():
    d = _def(timer=(("tick", 1),), produce=(), subscribe=())
    now = {"t": 0.0}
    e = _engine([d], timer=[("probe", "tick", 1.0)], clock=lambda: now["t"])
    _set(e, "probe", inn=1, out=0)  # 有输入，避开判据 2，单独验判据 6
    watch: dict = {}
    now["t"] = 10.0  # 该触发时刻 1.0 已过，引擎没取走 → 超期起点
    a = _anomaly_of("probe", e.bodies["probe"], e, 10.0, watch)
    now["t"] = 13.5
    a = _anomaly_of("probe", e.bodies["probe"], e, 13.5, watch)  # 持续 3s 后才报（防抖动）
    assert a["rules"][_rule_name(6)] is True
    assert a["severity"] == SEVERITY_WARN


def test_rule6_does_not_fire_instantly():
    """超期是持续状态，不是瞬间：刚超 1s 不报（与判据 1 同一防抖动口径）。"""
    d = _def(timer=(("tick", 1),), produce=(), subscribe=())
    now = {"t": 10.0}
    e = _engine([d], timer=[("probe", "tick", 1.0)], clock=lambda: now["t"])
    _set(e, "probe", inn=1, out=0)
    assert _anomaly_of("probe", e.bodies["probe"], e, 10.0, {}) is None


# ---------------------------------------------------------------- 严重度与覆盖
def test_severity_split_matches_document():
    assert set(ERROR_RULES) == {_rule_name(i) for i in (1, 3, 4, 5)}
    assert set(WARN_RULES) == {_rule_name(i) for i in (2, 6)}
    assert len(RULE_NAMES) == 6


def test_error_wins_over_warning():
    """错误压过警告（文档两个严重度）：同时命中 1 与 2 时是红框。"""
    d = _def(timer=(("tick", 1),))
    e = _engine([d], timer=[("probe", "tick", 1.0)])
    _set(e, "probe", inn=3, out=0)
    watch: dict = {}
    _anomaly_of("probe", e.bodies["probe"], e, 0.0, watch)
    a = _anomaly_of("probe", e.bodies["probe"], e, 5.0, watch)
    assert a["rules"][_rule_name(1)] and a["severity"] == SEVERITY_ERROR


def test_anomaly_carries_detail_panel_fields():
    """v18.0 §6.2「点开异常红框」五项所需数据都在异常对象里。"""
    d = _def()
    e = _engine([d])
    _set(e, "probe", inn=7, out=0)
    watch: dict = {}
    _anomaly_of("probe", e.bodies["probe"], e, 0.0, watch)
    a = _anomaly_of("probe", e.bodies["probe"], e, 4.0, watch)
    assert a["in"] == 7 and a["out"] == 0
    assert a["since"] == 0.0 and a["now"] == 4.0
    assert a["hint"], "必须有「建议检查什么」"


def test_no_anomaly_returns_none():
    d = _def()
    e = _engine([d], subs=[("sink", "out.s")])
    e.add_body(_Body(_def("sink", produce=(), subscribe=("out.s",))))
    _set(e, "probe", inn=5, out=5)
    assert _anomaly_of("probe", e.bodies["probe"], e, 9.0, {}) is None


# ---------------------------------------------------------------- U11：meta.self 不再永久误报
def test_real_system_meta_self_has_no_false_stream_break():
    """真实装配的 meta.self：它发布的两条流必须有真实订阅者，否则永久假红点（VERDICT-13 §2.3）。"""
    from v2.runtime.spawn import spawn

    rt = spawn(clock=lambda: 1.0)
    engine = rt["engine"]
    for stream in ("meta.bodies.generated", "meta.problems"):
        assert engine.bus.subscribers(stream), f"{stream} 无订阅者 → meta.self 会挂永久假红点"
    engine.counters["meta.self"] = {"in": 10, "out": 10}
    assert _anomaly_of("meta.self", engine.bodies["meta.self"], engine, 5.0, {}) is None
