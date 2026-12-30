# -*- coding: utf-8 -*-
"""MarginCalculatorBody（保证金计算 position.margin）统一体完备性测试。

R-F04-200 / F-POS-5：「F-POS-5 保证金计算 MarginCalculator
  输入：持仓、保证金规则
  输出：保证金占用、可用保证金
  本层 state：保证金规则
  用途：期货、融资融券需要计算保证金。保证金不足会被强平。」

§1 真实配置
- DSL 节点（config/business_graph.py）：id=position.margin，
  type=margin_calculator，label=保证金计算，role=operator，
  subscribe=[position.snapshot]，produce=[position.margin,
  position.margin.alert]，params={margin_rate: 0.5}（task10 G2
  增告警流）。
- 工厂（config/graph.py _factory_margin_calculator L2274-2290）：
  margin_rate=params.get("margin_rate", 0.5)——非 int/float（含
  字符串/None）→ ConfigError「margin_rate 必须是数值: %s（%r）」
  （严格 isinstance，无数值字符串强转，对照持仓簿 _require_float
  的宽进）；ctor ValueError（rate 不在 (0,1]）→ ConfigError「保
  证金计算 %s 配置非法: %s」。bool 是 int 子类：True→float 1.0
  静默合法、False→float 0.0 落区间错误（%r 显示 0.0，因工厂传
  float() 后的值）。
- 类（bodies/business.py L6882-6990）：margin_rate ∈ (0,1]；坏
  值 → ValueError「保证金率必须在 (0,1] 区间: %r」；state 8 键
  {margin_rate, gross, margin_used, available, snapshots, events,
  passed, alerts}；kind 守卫（L6920 只处理 position.snapshot）。

§2 全系统上下文
- 唯一输入流 position.snapshot：自然 26f 账本惰性 → margin 全
  零；自然 60f 21 件快照全部到达 → 21 件 margin 事件（G4 落地
  前 17 件；G4 闭环后公司行为调整经 delay1 落账多驱动 4 次再
  快照，g4-probe-out.json 校准）。
- 每件快照逐件重算：gross=Σ|qty|×last_price、
  margin_used=_round(gross×rate)、available=_round(equity−
  margin_used)；事件载荷含 as_of=_round(快照 ts)（26.4/64.8 为
  _round 后的轨迹浮点）。
- position.snapshot 注入同时到达 9 个订阅体（target_position/
  stress_test/reconciler/corporate_action/multi_account/
  attribution/performance/drawdown_ctrl/margin）——空持仓或数
  值载荷均安全；跨类 kind 注入被各体 kind 守卫跳过，无级联下
  单（target_position 只对 portfolio.target 事件行动，快照仅作
  侧输入）。

§3 功能面
- 保证金率变体：0.8（占用 445.30249）、1.0 边界（占用=gross）；
- 空持仓/负权益/缺 equity 键（默认 0.0 → available 负）/缺
  positions 键（gross 0）四类载荷；
- 跨类事件（流上 kind≠position.snapshot）被守卫跳过：零事件零
  状态变化；
- 保证金不足告警（F-POS-5 G2）：available<0 → 每次快照结算后
  发 1 条 position.margin.alert（rule=margin_call、shortfall=
  _round(-available,6)、subject=体 id）；available≥0 不发；
  state alerts 累加、stats 暴露；连续不足逐次累加；
- 只算不砍（强平属风控域）：available 为负如实上报＋告警，强平
  执行不属本域。

第二源纪律：自然 60f 以独立重放（_replay 镜像 _run 全语义，含
G2 告警分支）比对 17 件事件载荷与末态；变体以同批投递记录按各
自 rate 重放；常量锚点取自 b06_probe11_out.json（真实引擎一次
校准，2026-12-10）与 task10/g2-probe-out.json（G2 告警校准）。
"""
import pytest

from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError
from conftest import dsl_variant, replay_digest
from engine.envelope import new_event

BODY_ID = "position.margin"

_NODE = {
    "id": "position.margin",
    "type": "margin_calculator",
    "label": "保证金计算",
    "role": "operator",
    "subscribe": ["position.snapshot"],
    "produce": ["position.margin", "position.margin.alert"],
    "params": {"margin_rate": 0.5},
}

# 自然 60f 锚点（b06_probe11_out.json，真实引擎校准）
_NATURAL60_FIRST = {
    "gross_exposure": 1060.575544,
    "margin_rate": 0.5,
    "margin_used": 530.287772,
    "available_margin": 999469.394055,
    "equity": 999999.681827,
    "as_of": 26.4,
}
_NATURAL60_LAST = {
    "gross_exposure": 0.0,
    "margin_rate": 0.5,
    "margin_used": 0.0,
    "available_margin": 998939.106283,
    "equity": 998939.106283,
    "as_of": 64.8,
}
_NATURAL60_STATS = {
    "margin_rate": 0.5,
    "snapshots": 21,
    "gross": 0.0,
    "margin_used": 0.0,
    "available": 998939.106283,
    "events": 21,
    "passed": 21,
    "alerts": 0,
}


def _r(value):
    """镜像 bodies/business.py L30 _round（round(float(v), 6)）。"""
    return round(float(value), 6)


def _node():
    for node in BUSINESS_DSL["bodies"]:
        if node.get("id") == BODY_ID:
            return node
    raise AssertionError("DSL 缺少节点 %s" % BODY_ID)


def _events(graph):
    return [
        dict(record["envelope"]["payload"])
        for record in graph.events_of_body(BODY_ID, "position.margin")
    ]


def _delivered(graph):
    """margin 实际收到的快照记录（seq 序）。"""
    return [
        record
        for record in graph.trace_events(kind="position.snapshot", status="processed")
        if BODY_ID in (record.get("bodies") or [])
    ]


def _inject(graph, payload, kind="position.snapshot"):
    return graph.submit(
        "position.snapshot", "Evt", kind, "position.book", payload
    )


def _replay(records, rate=0.5):
    """独立第二源：镜像 _run（L6914-6990，含 G2 告警分支）逐件重算。"""
    state = {
        "margin_rate": rate,
        "gross": 0.0,
        "margin_used": 0.0,
        "available": 0.0,
        "snapshots": 0,
        "events": 0,
        "passed": 0,
        "alerts": 0,
    }
    events = []
    alerts = []
    for record in records:
        payload = record["envelope"]["payload"] or {}
        positions = dict(payload.get("positions") or {})
        equity = float(payload.get("equity", 0.0) or 0.0)
        gross = sum(
            abs(int(row.get("qty", 0) or 0)) * float(row.get("last_price", 0.0) or 0.0)
            for row in positions.values()
        )
        margin_used = _r(gross * rate)
        available = _r(equity - margin_used)
        state["gross"] = _r(gross)
        state["margin_used"] = margin_used
        state["available"] = available
        state["snapshots"] += 1
        state["events"] += 1
        state["passed"] += 1
        events.append(
            {
                "gross_exposure": _r(gross),
                "margin_rate": rate,
                "margin_used": margin_used,
                "available_margin": available,
                "equity": _r(equity),
                "as_of": _r(float(record["envelope"]["ts"])),
            }
        )
        if available < 0.0:
            # G2 告警分支：不足 → 1 条 margin_call
            state["alerts"] += 1
            alerts.append(
                {
                    "rule": "margin_call",
                    "available": available,
                    "shortfall": _r(-available),
                    "margin_used": margin_used,
                    "gross": _r(gross),
                    "equity": _r(equity),
                    "as_of": _r(float(record["envelope"]["ts"])),
                }
            )
    return {"state": state, "events": events, "alerts": alerts}


def test_wiring(make_graph):
    """【position.margin｜DSL 实例与接线｜合｜R-F04-200】

    节点/类/工厂三层接线：节点 dict 逐字段、state 8 键初值、
    margin_rate=0.5、stats 初值（G2 后含 alerts 0）。
    """
    assert _node() == _NODE
    graph = make_graph(dsl=BUSINESS_DSL)
    body = graph.body(BODY_ID)
    assert body.id == BODY_ID
    assert body.label == "保证金计算"
    assert body.subscribe == ["position.snapshot"]
    assert body.produce == ["position.margin", "position.margin.alert"]
    assert body.out_kinds == ["position.margin", "position.margin.alert"]
    assert body.margin_rate == 0.5
    state = body.state
    assert sorted(state) == [
        "alerts",
        "available",
        "events",
        "gross",
        "margin_rate",
        "margin_used",
        "passed",
        "snapshots",
    ]
    assert state["margin_rate"] == 0.5
    assert state["gross"] == 0.0
    assert state["margin_used"] == 0.0
    assert state["available"] == 0.0
    assert state["snapshots"] == 0
    assert state["events"] == 0
    assert state["passed"] == 0
    assert state["alerts"] == 0
    assert body.stats() == {
        "margin_rate": 0.5,
        "snapshots": 0,
        "gross": 0.0,
        "margin_used": 0.0,
        "available": 0.0,
        "events": 0,
        "passed": 0,
        "alerts": 0,
    }
    assert BODY_ID in graph.engine.subscription_table.get("position.snapshot", ())


def test_natural_inert_26f(make_graph):
    """【position.margin｜用例｜正｜R-F04-200】

    自然 26f：账本惰性 → 零快照到达 → margin 全零零事件。
    """
    graph = make_graph(dsl=BUSINESS_DSL)
    graph.run(26)
    assert _delivered(graph) == []
    assert _events(graph) == []
    assert graph.body(BODY_ID).stats() == {
        "margin_rate": 0.5,
        "snapshots": 0,
        "gross": 0.0,
        "margin_used": 0.0,
        "available": 0.0,
        "events": 0,
        "passed": 0,
        "alerts": 0,
    }


def test_natural_events_second_source_60f(make_graph):
    """【position.margin｜用例｜正｜R-F04-200】

    自然 60f 第二源：21 件快照独立重放 → 21 件 margin 事件逐件
    比对；首件 {gross 1060.575544, used 530.287772, as_of 26.4}、
    末件 {gross 0.0, used 0.0, available 998939.106283, as_of
    64.8}（G4 闭环后全退市归零，g4-probe-out.json）verbatim；
    stats verbatim。
    """
    graph = make_graph(dsl=BUSINESS_DSL)
    graph.run(60)
    delivered = _delivered(graph)
    assert len(delivered) == 21
    replay = _replay(delivered)
    events = _events(graph)
    assert len(events) == 21
    assert events == replay["events"]
    assert events[0] == _NATURAL60_FIRST
    assert events[-1] == _NATURAL60_LAST
    body = graph.body(BODY_ID)
    assert body.state == replay["state"]
    assert body.stats() == _NATURAL60_STATS


def test_margin_rate_variant_08(make_graph):
    """【position.margin｜用例｜正｜R-F04-200】

    margin_rate=0.8 变体：同批 21 件快照 → 末件 used 0.0、
    available 998939.106283（G4 闭环末态归零）；stats margin_rate
    0.8。
    """
    graph = make_graph(dsl=dsl_variant(BODY_ID, params={"margin_rate": 0.8}))
    graph.run(60)
    delivered = _delivered(graph)
    assert len(delivered) == 21
    replay = _replay(delivered, rate=0.8)
    events = _events(graph)
    assert len(events) == 21
    assert events == replay["events"]
    assert events[-1] == {
        "gross_exposure": 0.0,
        "margin_rate": 0.8,
        "margin_used": 0.0,
        "available_margin": 998939.106283,
        "equity": 998939.106283,
        "as_of": 64.8,
    }
    assert graph.body(BODY_ID).stats() == {
        "margin_rate": 0.8,
        "snapshots": 21,
        "gross": 0.0,
        "margin_used": 0.0,
        "available": 998939.106283,
        "events": 21,
        "passed": 21,
        "alerts": 0,
    }


def test_margin_rate_boundary_one(make_graph):
    """【position.margin｜用例｜正｜R-F04-200】

    margin_rate=1.0（区间右边界合法）：同批 21 件快照 → 末件
    占用=gross=0.0、available 998939.106283（G4 闭环末态归零）。
    """
    graph = make_graph(dsl=dsl_variant(BODY_ID, params={"margin_rate": 1.0}))
    graph.run(60)
    events = _events(graph)
    assert len(events) == 21
    assert events[-1] == {
        "gross_exposure": 0.0,
        "margin_rate": 1.0,
        "margin_used": 0.0,
        "available_margin": 998939.106283,
        "equity": 998939.106283,
        "as_of": 64.8,
    }
    assert events == _replay(_delivered(graph), rate=1.0)["events"]


def test_injected_empty_positions_snapshot(make_graph):
    """【position.margin｜用例｜正｜R-F04-200】

    注入空持仓快照：gross 0、used 0、available=equity=1000000.0、
    as_of 0.0（注入时钟起点）。
    """
    graph = make_graph(dsl=BUSINESS_DSL)
    _inject(graph, {"positions": {}, "equity": 1000000.0})
    graph.run(1)
    events = _events(graph)
    assert events == [
        {
            "gross_exposure": 0.0,
            "margin_rate": 0.5,
            "margin_used": 0.0,
            "available_margin": 1000000.0,
            "equity": 1000000.0,
            "as_of": 0.0,
        }
    ]
    assert events == _replay(_delivered(graph))["events"]
    state = graph.body(BODY_ID).state
    assert state["snapshots"] == 1
    assert state["events"] == 1
    assert state["passed"] == 1


def test_injected_negative_equity(make_graph):
    """【position.margin｜用例｜正｜R-F04-200】

    注入负权益快照：available −50.0 如实上报（只算不砍，强平属
    风控域）。
    """
    graph = make_graph(dsl=BUSINESS_DSL)
    _inject(graph, {"positions": {}, "equity": -50.0})
    graph.run(1)
    assert _events(graph) == [
        {
            "gross_exposure": 0.0,
            "margin_rate": 0.5,
            "margin_used": 0.0,
            "available_margin": -50.0,
            "equity": -50.0,
            "as_of": 0.0,
        }
    ]


def test_injected_missing_equity_key(make_graph):
    """【position.margin｜用例｜反｜R-F04-200】

    缺 equity 键 → 默认 0.0：持仓 3×4.0 → gross 12.0、used 6.0、
    available −6.0（equity 0）。
    """
    graph = make_graph(dsl=BUSINESS_DSL)
    _inject(graph, {"positions": {"SYMA.SZ": {"qty": 3, "last_price": 4.0}}})
    graph.run(1)
    assert _events(graph) == [
        {
            "gross_exposure": 12.0,
            "margin_rate": 0.5,
            "margin_used": 6.0,
            "available_margin": -6.0,
            "equity": 0.0,
            "as_of": 0.0,
        }
    ]
    assert _events(graph) == _replay(_delivered(graph))["events"]


def test_injected_missing_positions_key(make_graph):
    """【position.margin｜用例｜反｜R-F04-200】

    缺 positions 键 → 默认 {}：gross 0、used 0、available=equity
    =123.0。
    """
    graph = make_graph(dsl=BUSINESS_DSL)
    _inject(graph, {"equity": 123.0})
    graph.run(1)
    assert _events(graph) == [
        {
            "gross_exposure": 0.0,
            "margin_rate": 0.5,
            "margin_used": 0.0,
            "available_margin": 123.0,
            "equity": 123.0,
            "as_of": 0.0,
        }
    ]


def test_injected_cross_kind_skipped(make_graph):
    """【position.margin｜用例｜反｜R-F04-200】

    跨类事件（position.snapshot 流上 kind=position.margin）被
    L6920 kind 守卫跳过：零事件零状态变化零 stats 增量（兄弟体
    不受扰，探针 b06_probe11 I 节证实）。
    """
    graph = make_graph(dsl=BUSINESS_DSL)
    _inject(
        graph,
        {"positions": {}, "equity": 0.0},
        kind="position.margin",
    )
    graph.run(1)
    assert _events(graph) == []
    assert graph.body(BODY_ID).stats() == {
        "margin_rate": 0.5,
        "snapshots": 0,
        "gross": 0.0,
        "margin_used": 0.0,
        "available": 0.0,
        "events": 0,
        "passed": 0,
        "alerts": 0,
    }


def test_injected_nonnumeric_equity_skipped(make_graph):
    """【position.margin｜用例｜反｜R-F04-200】

    E-1 连带修复回归（任务11 R4 批准，同流防护对称）：equity 非数值
    （"x"）快照经引擎调用形态 body.fn(body.state, [evt])
    （engine/core.py L278）直调——修复前 float() 抛 ValueError 崩整帧；
    修复后跳过该事件：不抛异常、零状态增量（snapshots/events/passed
    不动）、不产 position.margin 事件；正常数值 equity 快照路径回归
    逐位不变（含第二源）。
    """
    graph = make_graph(dsl=BUSINESS_DSL)
    body = graph.body(BODY_ID)
    bad = new_event(
        "Evt", "position.snapshot", "position.book",
        {"positions": {}, "equity": "x"},
        {"body": "test.inject"},
        ts=1.2,
    )
    new_state, out_events = body.fn(body.state, [bad])  # 修复前此处 ValueError
    assert new_state["snapshots"] == 0  # 跳过：零状态增量
    assert new_state["events"] == 0
    assert new_state["passed"] == 0
    assert out_events == []  # 不产 margin 事件
    assert body.state["snapshots"] == 0  # 直调不回写真图状态（deepcopy 语义）
    # 正常路径回归：数值 equity 快照照常逐件重算产出（逐位＋第二源）
    _inject(graph, {"positions": {}, "equity": 1000000.0})
    graph.run(1)
    events = _events(graph)
    assert events == [
        {
            "gross_exposure": 0.0,
            "margin_rate": 0.5,
            "margin_used": 0.0,
            "available_margin": 1000000.0,
            "equity": 1000000.0,
            "as_of": 0.0,
        }
    ]
    assert events == _replay(_delivered(graph))["events"]
    state = graph.body(BODY_ID).state
    assert state["snapshots"] == 1
    assert state["events"] == 1
    assert state["passed"] == 1


@pytest.mark.parametrize(
    ("case_id", "rate"),
    [("rate_string", "0.5"), ("rate_none", None)],
    ids=["rate=string", "rate=None"],
)
def test_config_rate_not_number(make_graph, case_id, rate):
    """【position.margin｜配置反例｜反｜R-F04-200】

    非数值 margin_rate（字符串/None）→ ConfigError「margin_rate
    必须是数值: position.margin（%r）」——严格 isinstance，无数值
    字符串强转（对照持仓簿 cash 的宽进，记 verdicts）。
    """
    with pytest.raises(
        ConfigError, match="margin_rate 必须是数值: position\\.margin（%s）" % repr(rate).replace("\\", "\\\\")
    ):
        make_graph(dsl=dsl_variant(BODY_ID, params={"margin_rate": rate}))


@pytest.mark.parametrize(
    ("case_id", "rate"),
    [("rate_too_big", 1.5), ("rate_zero", 0.0), ("rate_negative", -0.5)],
    ids=["rate=1.5", "rate=0.0", "rate=-0.5"],
)
def test_config_rate_out_of_range(make_graph, case_id, rate):
    """【position.margin｜配置反例｜反｜R-F04-200】

    margin_rate 不在 (0,1] → ctor ValueError 被工厂包装：「保证金
    计算 position.margin 配置非法: 保证金率必须在 (0,1] 区间: %r」。
    """
    with pytest.raises(
        ConfigError,
        match="保证金计算 position\\.margin 配置非法: 保证金率必须在 \\(0,1\\] 区间: %s" % repr(rate).replace("\\", "\\\\"),
    ):
        make_graph(dsl=dsl_variant(BODY_ID, params={"margin_rate": rate}))


def test_config_bool_coercion(make_graph):
    """【position.margin｜用例｜合｜R-F04-200】

    bool 是 int 子类：True → float 1.0 静默合法（stats
    margin_rate 1.0）；False → float 0.0 落区间错误，%r 显示 0.0
    （工厂传 float() 后的值）——静默缺口记 verdicts。
    """
    graph = make_graph(dsl=dsl_variant(BODY_ID, params={"margin_rate": True}))
    assert graph.body(BODY_ID).stats()["margin_rate"] == 1.0
    with pytest.raises(
        ConfigError,
        match="保证金计算 position\\.margin 配置非法: 保证金率必须在 \\(0,1\\] 区间: 0\\.0",
    ):
        make_graph(dsl=dsl_variant(BODY_ID, params={"margin_rate": False}))


# ---- G2（task10）：保证金不足告警 position.margin.alert ----


def _alerts(graph):
    return [
        dict(record["envelope"]["payload"])
        for record in graph.events_of_body(BODY_ID, "position.margin.alert")
    ]


def test_g2_alert_negative_available(make_graph):
    """【position.margin｜用例｜正｜R-F04-200】

    G2 告警正例：available −50.0 < 0 → 恰 1 条
    position.margin.alert（rule=margin_call、shortfall 50.0、
    subject=体 id、流=position.margin.alert）；state alerts==1、
    stats alerts==1。校准 g2-probe-out.json negative_available。
    """
    graph = make_graph(dsl=BUSINESS_DSL)
    _inject(graph, {"positions": {}, "equity": -50.0})
    graph.run(1)
    assert _alerts(graph) == [
        {
            "rule": "margin_call",
            "available": -50.0,
            "shortfall": 50.0,
            "margin_used": 0.0,
            "gross": 0.0,
            "equity": -50.0,
            "as_of": 0.0,
        }
    ]
    body = graph.body(BODY_ID)
    assert body.state["alerts"] == 1
    assert body.stats()["alerts"] == 1
    subjects = [
        record["envelope"].get("subject")
        for record in graph.events_of_body(BODY_ID, "position.margin.alert")
    ]
    assert subjects == [BODY_ID]
    streams = sorted(
        {
            record["stream"]
            for record in graph.trace_events(kind="position.margin.alert")
        }
    )
    assert streams == ["position.margin.alert"]


def test_g2_alert_positive_available_silent(make_graph):
    """【position.margin｜用例｜反｜R-F04-200】

    G2 告警反例：available 1000000.0 ≥ 0 → 零告警事件、state
    alerts==0（只在不足时发，不重复既有 margin 流）。校准
    g2-probe-out.json positive_available_silent。
    """
    graph = make_graph(dsl=BUSINESS_DSL)
    _inject(graph, {"positions": {}, "equity": 1000000.0})
    graph.run(1)
    assert _alerts(graph) == []
    assert graph.body(BODY_ID).state["alerts"] == 0


def test_g2_alert_two_consecutive_shortfalls(make_graph):
    """【position.margin｜用例｜合｜R-F04-200】

    G2 连续不足：两次负可用（−6.0 → −17.0）逐次累加
    alerts==2、恰 2 条 alert 事件（as_of 0.0/1.2 帧时间戳）。
    校准 g2-probe-out.json two_consecutive。
    """
    graph = make_graph(dsl=BUSINESS_DSL)
    _inject(graph, {"positions": {"SYMA.SZ": {"qty": 3, "last_price": 4.0}}})
    graph.run(1)
    _inject(
        graph,
        {
            "positions": {"SYMB.SZ": {"qty": 2, "last_price": 5.0}},
            "equity": -12.0,
        },
    )
    graph.run(1)
    assert _alerts(graph) == [
        {
            "rule": "margin_call",
            "available": -6.0,
            "shortfall": 6.0,
            "margin_used": 6.0,
            "gross": 12.0,
            "equity": 0.0,
            "as_of": 0.0,
        },
        {
            "rule": "margin_call",
            "available": -17.0,
            "shortfall": 17.0,
            "margin_used": 5.0,
            "gross": 10.0,
            "equity": -12.0,
            "as_of": 1.2,
        },
    ]
    body = graph.body(BODY_ID)
    assert body.state["alerts"] == 2
    assert body.stats()["alerts"] == 2


def test_determinism_replay(make_graph):
    """【position.margin｜用例｜正｜R-F04-200】

    复跑等价：同 DSL 同种子 60f 两遍 digest 全等。LAST。
    """
    first = replay_digest(make_graph, BUSINESS_DSL, 60, seed=7)
    second = replay_digest(make_graph, BUSINESS_DSL, 60, seed=7)
    assert first == second
