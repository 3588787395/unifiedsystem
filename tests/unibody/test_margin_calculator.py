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
  subscribe=[position.snapshot]，produce=[position.margin]，
  params={margin_rate: 0.5}。
- 工厂（config/graph.py _factory_margin_calculator L2274-2290）：
  margin_rate=params.get("margin_rate", 0.5)——非 int/float（含
  字符串/None）→ ConfigError「margin_rate 必须是数值: %s（%r）」
  （严格 isinstance，无数值字符串强转，对照持仓簿 _require_float
  的宽进）；ctor ValueError（rate 不在 (0,1]）→ ConfigError「保
  证金计算 %s 配置非法: %s」。bool 是 int 子类：True→float 1.0
  静默合法、False→float 0.0 落区间错误（%r 显示 0.0，因工厂传
  float() 后的值）。
- 类（bodies/business.py L6882-6964）：margin_rate ∈ (0,1]；坏
  值 → ValueError「保证金率必须在 (0,1] 区间: %r」；state 7 键
  {margin_rate, gross, margin_used, available, snapshots, events,
  passed}；kind 守卫（L6919 只处理 position.snapshot）。

§2 全系统上下文
- 唯一输入流 position.snapshot：自然 26f 账本惰性 → margin 全
  零；自然 60f 17 件快照全部到达（投递迭代 30..60）→ 17 件
  margin 事件。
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
- 只算不砍（强平属风控域）：available 为负仅如实上报。

第二源纪律：自然 60f 以独立重放（_replay 镜像 _run 全语义）比
对 17 件事件载荷与末态；变体以同批投递记录按各自 rate 重放；
常量锚点取自 b06_probe11_out.json（真实引擎一次校准，
2026-12-10）。
"""
import pytest

from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError
from conftest import dsl_variant, replay_digest

BODY_ID = "position.margin"

_NODE = {
    "id": "position.margin",
    "type": "margin_calculator",
    "label": "保证金计算",
    "role": "operator",
    "subscribe": ["position.snapshot"],
    "produce": ["position.margin"],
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
    "gross_exposure": 556.628112,
    "margin_rate": 0.5,
    "margin_used": 278.314056,
    "available_margin": 999217.420339,
    "equity": 999495.734395,
    "as_of": 64.8,
}
_NATURAL60_STATS = {
    "margin_rate": 0.5,
    "snapshots": 17,
    "gross": 556.628112,
    "margin_used": 278.314056,
    "available": 999217.420339,
    "events": 17,
    "passed": 17,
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
    """独立第二源：镜像 _run（L6914-6953）逐件重算。"""
    state = {
        "margin_rate": rate,
        "gross": 0.0,
        "margin_used": 0.0,
        "available": 0.0,
        "snapshots": 0,
        "events": 0,
        "passed": 0,
    }
    events = []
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
    return {"state": state, "events": events}


def test_wiring(make_graph):
    """【position.margin｜DSL 实例与接线｜合｜R-F04-200】

    节点/类/工厂三层接线：节点 dict 逐字段、state 7 键初值、
    margin_rate=0.5、stats 初值。
    """
    assert _node() == _NODE
    graph = make_graph(dsl=BUSINESS_DSL)
    body = graph.body(BODY_ID)
    assert body.id == BODY_ID
    assert body.label == "保证金计算"
    assert body.subscribe == ["position.snapshot"]
    assert body.produce == ["position.margin"]
    assert body.out_kinds == ["position.margin"]
    assert body.margin_rate == 0.5
    state = body.state
    assert sorted(state) == [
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
    assert body.stats() == {
        "margin_rate": 0.5,
        "snapshots": 0,
        "gross": 0.0,
        "margin_used": 0.0,
        "available": 0.0,
        "events": 0,
        "passed": 0,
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
    }


def test_natural_events_second_source_60f(make_graph):
    """【position.margin｜用例｜正｜R-F04-200】

    自然 60f 第二源：17 件快照独立重放 → 17 件 margin 事件逐件
    比对；首件 {gross 1060.575544, used 530.287772, as_of 26.4}、
    末件 {gross 556.628112, used 278.314056, available
    999217.420339, as_of 64.8} verbatim；stats verbatim。
    """
    graph = make_graph(dsl=BUSINESS_DSL)
    graph.run(60)
    delivered = _delivered(graph)
    assert len(delivered) == 17
    replay = _replay(delivered)
    events = _events(graph)
    assert len(events) == 17
    assert events == replay["events"]
    assert events[0] == _NATURAL60_FIRST
    assert events[-1] == _NATURAL60_LAST
    body = graph.body(BODY_ID)
    assert body.state == replay["state"]
    assert body.stats() == _NATURAL60_STATS


def test_margin_rate_variant_08(make_graph):
    """【position.margin｜用例｜正｜R-F04-200】

    margin_rate=0.8 变体：同批 17 件快照 → used 445.30249、
    available 999050.431905；stats margin_rate 0.8。
    """
    graph = make_graph(dsl=dsl_variant(BODY_ID, params={"margin_rate": 0.8}))
    graph.run(60)
    delivered = _delivered(graph)
    assert len(delivered) == 17
    replay = _replay(delivered, rate=0.8)
    events = _events(graph)
    assert len(events) == 17
    assert events == replay["events"]
    assert events[-1] == {
        "gross_exposure": 556.628112,
        "margin_rate": 0.8,
        "margin_used": 445.30249,
        "available_margin": 999050.431905,
        "equity": 999495.734395,
        "as_of": 64.8,
    }
    assert graph.body(BODY_ID).stats() == {
        "margin_rate": 0.8,
        "snapshots": 17,
        "gross": 556.628112,
        "margin_used": 445.30249,
        "available": 999050.431905,
        "events": 17,
        "passed": 17,
    }


def test_margin_rate_boundary_one(make_graph):
    """【position.margin｜用例｜正｜R-F04-200】

    margin_rate=1.0（区间右边界合法）：占用=gross=556.628112、
    available 998939.106283。
    """
    graph = make_graph(dsl=dsl_variant(BODY_ID, params={"margin_rate": 1.0}))
    graph.run(60)
    events = _events(graph)
    assert len(events) == 17
    assert events[-1] == {
        "gross_exposure": 556.628112,
        "margin_rate": 1.0,
        "margin_used": 556.628112,
        "available_margin": 998939.106283,
        "equity": 999495.734395,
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
    L6919 kind 守卫跳过：零事件零状态变化零 stats 增量（兄弟体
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
    }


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


def test_determinism_replay(make_graph):
    """【position.margin｜用例｜正｜R-F04-200】

    复跑等价：同 DSL 同种子 60f 两遍 digest 全等。LAST。
    """
    first = replay_digest(make_graph, BUSINESS_DSL, 60, seed=7)
    second = replay_digest(make_graph, BUSINESS_DSL, 60, seed=7)
    assert first == second
