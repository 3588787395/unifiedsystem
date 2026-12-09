# -*- coding: utf-8 -*-
"""drawdown_ctrl（净值回撤控制）统一体完整测试——B07 risk 域。

r_specific：R-F04-164（净值回撤控制：peak 峰值棘轮、drawdown=(peak-
equity)/peak、≥clear_threshold 建议清仓（scale 0）、≥reduce_threshold
建议减仓（scale reduce_scale）、回落解除回 watch；沿动作变化边缘触发
发 risk.drawdown_ctrl 建议流（不接订单路径）并附 risk.alert 告警；建
议性输出、与 RiskDrawdownBody 敞口监控语义无关互不复用）。

§1 真实配置：BUSINESS_DSL 节点 risk.drawdown_ctrl（type drawdown_ctrl，
    params {reduce_threshold 0.05, clear_threshold 0.10, reduce_scale
    0.5}，subscribe position.snapshot，produce [risk.drawdown_ctrl,
    risk.alert]；含 ports 键 {in/out 家族标注}）。
§2 全系统上下文：真实全量图运行（build_system，seed=7）：
    position.snapshot（9 消费者共享流）→ risk.drawdown_ctrl →
    risk.drawdown_ctrl/risk.alert（advisory 悬垂流）。
§3 功能面：DSL 实例与初态、前 5 帧静默期、五步序列 watch→reduce→
    clear→watch→reduce 边缘触发（ctrl 4 事件＋alert 3 事件＋stats 全
    键；二次源逐位复算）、首例 watch 无事件、阈值恰等界含端（0.05
    reduce、0.10 clear）、峰值棘轮、非正净值/缺 equity 跳过（非数值
    equity 全图不可达：同流 RiskStressTesterBody L5263 无防护 float
    先崩整帧，本体有 try/except 防护——同流不对称呈报项）、
    40 帧自然流全量第二源（updates 7、advisories 0、drawdown
    0.00031484）、直构无校验呈报项（反）、工厂校验（反）＋NaN 链式
    比较拦截对照、确定性复跑等价。

第二源纪律：期望值由本文件内联重实现（equity>0 才处理、peak棘轮、
    drawdown=(peak-equity)/peak、含端阈值比较、边缘触发、ctrl=dict
    (detail, kind="drawdown_ctrl")、alert 仅 reduce/clear，逐位镜像
    bodies.business.DrawdownControllerBody L8578-8638）从
    position.snapshot trace 记录（processed，按 seq）独立复算；绝不
    import 被测实现求期望。
"""

import pytest

from bodies.business import DrawdownControllerBody
from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError
from conftest import dsl_variant, replay_digest

BODY_ID = "risk.drawdown_ctrl"
NODE_TYPE = "drawdown_ctrl"

# position.snapshot 共享流全量消费者（探针 3 subscription_table 实测 9 项）
POSITION_SNAPSHOT_CONSUMERS = {
    "metrics.performance",
    "portfolio.target_position",
    "position.attribution",
    "position.corporate_action",
    "position.margin",
    "position.multi_account",
    "position.reconciler",
    "risk.drawdown_ctrl",
    "risk.stress_test",
}

INITIAL_STATE = {
    "peak": 0.0,
    "equity": 0.0,
    "drawdown": 0.0,
    "action": "watch",
    "updates": 0,
    "advisories": 0,
}


def _node():
    for node in BUSINESS_DSL["bodies"]:
        if node.get("id") == BODY_ID:
            return node
    raise AssertionError("DSL 缺少节点: %s" % BODY_ID)


def _r(value, digits=6):
    return round(float(value), int(digits))


def _ps(equity, ts):
    """position.snapshot 自然形状（探针 2 实测样例镜像）。"""
    return {
        "cash": float(equity),
        "positions": {},
        "equity": float(equity),
        "realized": 0.0,
        "turnover": 0.0,
        "date": "",
    }


def _stream_decl(name):
    for item in BUSINESS_DSL["streams"]:
        if item.get("name") == name:
            return item
    raise AssertionError("DSL 缺少流声明: %s" % name)


def _snapshot_records(graph):
    return [
        record
        for record in graph.trace_events(kind="position.snapshot")
        if record["status"] == "processed"
    ]


def _ctrl_second(records, params):
    """第二源：逐位镜像 DrawdownControllerBody._run 峰值棘轮与边缘触发。

    返回 (updates, advisories, peak, equity, drawdown, action,
    ctrl, alert)。
    """
    reduce_threshold = float(params["reduce_threshold"])
    clear_threshold = float(params["clear_threshold"])
    reduce_scale = float(params["reduce_scale"])
    peak = equity = drawdown = 0.0
    action = "watch"
    updates = advisories = 0
    ctrl, alert = [], []
    for record in records:
        payload = record["envelope"]["payload"]
        if "equity" not in payload:
            continue
        try:
            equity = float(payload.get("equity", 0.0) or 0.0)
        except (TypeError, ValueError):
            continue
        if equity <= 0.0:
            continue
        updates += 1
        peak = max(peak, equity)
        drawdown = (peak - equity) / peak if peak > 0.0 else 0.0
        scale = 1.0
        next_action = "watch"
        if drawdown >= clear_threshold:
            next_action = "clear"
            scale = 0.0
        elif drawdown >= reduce_threshold:
            next_action = "reduce"
            scale = reduce_scale
        if next_action == action:
            action = next_action
            continue
        action = next_action
        advisories += 1
        detail = {
            "equity": _r(equity),
            "peak": _r(peak),
            "drawdown": _r(drawdown, 8),
            "action": action,
            "scale": _r(scale),
        }
        ctrl.append(dict(detail, kind="drawdown_ctrl"))
        if action in ("reduce", "clear"):
            alert.append({"reason": "drawdown_%s" % action, **detail})
    # 状态口径：体存 drawdown=_round(drawdown, 8)（阈值比较用原值）
    drawdown = _r(drawdown, 8)
    return updates, advisories, peak, equity, drawdown, action, ctrl, alert


def test_dsl_instance_and_wiring(full_graph):
    """【drawdown_ctrl｜用例｜合｜R-F04-164】DSL 实例（含 ports 家族标注）、
    初态与装配。"""
    node = _node()
    assert node["type"] == NODE_TYPE
    assert node["label"] == "净值回撤控制"
    assert node["role"] == "operator"
    assert node["subscribe"] == ["position.snapshot"]
    assert node["produce"] == ["risk.drawdown_ctrl", "risk.alert"]
    assert node["params"] == {
        "reduce_threshold": 0.05,
        "clear_threshold": 0.10,
        "reduce_scale": 0.5,
    }
    assert node["ports"] == {
        "in": {"position.snapshot": {"family": "Position"}},
        "out": {
            "risk.drawdown_ctrl": {"family": "Drawdown"},
            "risk.alert": {"family": "Alert"},
        },
    }

    body = full_graph.body(BODY_ID)
    assert isinstance(body, DrawdownControllerBody)
    assert body.id == BODY_ID
    assert body.subscribe == ["position.snapshot"]
    assert body.produce == ["risk.drawdown_ctrl", "risk.alert"]
    assert body.state == dict(INITIAL_STATE)
    assert body.reduce_threshold == 0.05
    assert body.clear_threshold == 0.10
    assert body.reduce_scale == 0.5

    # 装配：快照流 9 消费者全集；两出流 advisory 悬垂
    assert set(full_graph.engine.subscription_table["position.snapshot"]) == (
        POSITION_SNAPSHOT_CONSUMERS
    )
    assert full_graph.engine.subscription_table["risk.drawdown_ctrl"] == []
    assert full_graph.engine.subscription_table["risk.alert"] == []
    assert _stream_decl("risk.drawdown_ctrl") == {
        "name": "risk.drawdown_ctrl",
        "schema": ["risk.drawdown_ctrl"],
        "key": "subject",
        "order": "FIFO",
        "buffer": "Bounded",
        "semantics": "Snapshot",
        "capacity": 64,
    }
    assert _stream_decl("risk.alert") == {
        "name": "risk.alert",
        "schema": ["risk.alert"],
        "key": "subject",
        "order": "FIFO",
        "buffer": "Bounded",
        "semantics": "Snapshot",
        "capacity": 32,
    }


def test_silence_first_frames(full_graph):
    """【drawdown_ctrl｜用例｜正｜R-F04-164】前 5 帧静默：初态不动。"""
    full_graph.run(5)
    assert full_graph.body(BODY_ID).state == dict(INITIAL_STATE)
    assert full_graph.payloads("risk.drawdown_ctrl") == []
    assert full_graph.payloads("risk.alert") == []
    assert full_graph.pushed("risk.drawdown_ctrl") == 0
    assert full_graph.pushed("risk.alert") == 0


def test_injection_edge_trigger_sequence(full_graph):
    """【drawdown_ctrl｜用例｜合｜R-F04-164】五步序列 1e6→940k→890k→1e6
    →930k：watch→reduce→clear→watch→reduce 沿动作变化边缘触发，首例
    watch 无事件、watch 解除无告警（探针 S6 校准；二次源逐位复算）。"""
    steps = [1000000, 940000, 890000, 1000000, 930000]
    for index, equity in enumerate(steps):
        ts = 1.2 + 1.2 * index
        full_graph.submit(
            "position.snapshot", "Evt", "position.snapshot", "position.book",
            _ps(equity, ts), ts=ts,
        )
        full_graph.run(1)
    state = full_graph.body(BODY_ID).state
    assert state == dict(
        INITIAL_STATE,
        peak=1000000.0,
        equity=930000.0,
        drawdown=0.07,
        action="reduce",
        updates=5,
        advisories=4,
    )
    ctrl = full_graph.payloads("risk.drawdown_ctrl")
    assert ctrl == [
        {"equity": 940000.0, "peak": 1000000.0, "drawdown": 0.06,
         "action": "reduce", "scale": 0.5, "kind": "drawdown_ctrl"},
        {"equity": 890000.0, "peak": 1000000.0, "drawdown": 0.11,
         "action": "clear", "scale": 0.0, "kind": "drawdown_ctrl"},
        {"equity": 1000000.0, "peak": 1000000.0, "drawdown": 0.0,
         "action": "watch", "scale": 1.0, "kind": "drawdown_ctrl"},
        {"equity": 930000.0, "peak": 1000000.0, "drawdown": 0.07,
         "action": "reduce", "scale": 0.5, "kind": "drawdown_ctrl"},
    ]
    alert = full_graph.payloads("risk.alert")
    assert alert == [
        {"reason": "drawdown_reduce", "equity": 940000.0,
         "peak": 1000000.0, "drawdown": 0.06, "action": "reduce",
         "scale": 0.5},
        {"reason": "drawdown_clear", "equity": 890000.0,
         "peak": 1000000.0, "drawdown": 0.11, "action": "clear",
         "scale": 0.0},
        {"reason": "drawdown_reduce", "equity": 930000.0,
         "peak": 1000000.0, "drawdown": 0.07, "action": "reduce",
         "scale": 0.5},
    ]
    body = full_graph.body(BODY_ID)
    assert body.stats() == {
        "updates": 5,
        "advisories": 4,
        "equity": 930000.0,
        "peak": 1000000.0,
        "drawdown": 0.07,
        "action": "reduce",
        "reduce_threshold": 0.05,
        "clear_threshold": 0.1,
    }
    # 第二源：五步边缘触发逐位复算
    records = _snapshot_records(full_graph)
    assert len(records) == 5
    (updates, advisories, peak, equity, drawdown, action,
     ctrl2, alert2) = _ctrl_second(records, _node()["params"])
    assert (updates, advisories) == (5, 4)
    assert (peak, equity, drawdown, action) == (1000000.0, 930000.0, 0.07,
                                                "reduce")
    assert ctrl2 == ctrl
    assert alert2 == alert


def test_injection_first_watch_no_event(full_graph):
    """【drawdown_ctrl｜用例｜正｜R-F04-164】首例净值新高动作仍 watch：
    与初态同动作无边缘、无事件。"""
    full_graph.submit(
        "position.snapshot", "Evt", "position.snapshot", "position.book",
        _ps(1000000, 1.2), ts=1.2,
    )
    full_graph.run(1)
    state = full_graph.body(BODY_ID).state
    assert state == dict(
        INITIAL_STATE, peak=1000000.0, equity=1000000.0, updates=1
    )
    assert full_graph.payloads("risk.drawdown_ctrl") == []
    assert full_graph.payloads("risk.alert") == []


def test_injection_threshold_boundary_inclusive(full_graph):
    """【drawdown_ctrl｜用例｜反｜R-F04-164】阈值恰等界含端：drawdown
    0.05≥reduce_threshold 触发 reduce、0.10≥clear_threshold 触发
    clear（严格序：clear 先判）。"""
    steps = [1000000, 950000, 900000]
    for index, equity in enumerate(steps):
        ts = 1.2 + 1.2 * index
        full_graph.submit(
            "position.snapshot", "Evt", "position.snapshot", "position.book",
            _ps(equity, ts), ts=ts,
        )
        full_graph.run(1)
    state = full_graph.body(BODY_ID).state
    assert state["updates"] == 3
    assert state["advisories"] == 2
    assert state["action"] == "clear"
    assert state["drawdown"] == 0.1
    ctrl = full_graph.payloads("risk.drawdown_ctrl")
    assert ctrl[0] == {"equity": 950000.0, "peak": 1000000.0,
                       "drawdown": 0.05, "action": "reduce", "scale": 0.5,
                       "kind": "drawdown_ctrl"}
    assert ctrl[1] == {"equity": 900000.0, "peak": 1000000.0,
                       "drawdown": 0.1, "action": "clear", "scale": 0.0,
                       "kind": "drawdown_ctrl"}


def test_injection_peak_ratchet(full_graph):
    """【drawdown_ctrl｜用例｜正｜R-F04-164】峰值棘轮：新高上移 peak，
    回撤以新峰为基（120 万峰回撤 1/12→reduce）。"""
    steps = [1000000, 1200000, 1100000]
    for index, equity in enumerate(steps):
        ts = 1.2 + 1.2 * index
        full_graph.submit(
            "position.snapshot", "Evt", "position.snapshot", "position.book",
            _ps(equity, ts), ts=ts,
        )
        full_graph.run(1)
    state = full_graph.body(BODY_ID).state
    assert state["peak"] == 1200000.0
    assert state["equity"] == 1100000.0
    assert state["drawdown"] == 0.08333333
    assert state["action"] == "reduce"
    assert state["advisories"] == 1
    assert full_graph.payloads("risk.drawdown_ctrl") == [
        {"equity": 1100000.0, "peak": 1200000.0, "drawdown": 0.08333333,
         "action": "reduce", "scale": 0.5, "kind": "drawdown_ctrl"}
    ]


def test_injection_invalid_snapshots_skipped(full_graph):
    """【drawdown_ctrl｜用例｜反｜R-F04-164】非正净值/缺 equity 键全跳
    过：状态不动（源码 L8583-8590 continue 链）。

    非数值 equity（如 "x"）的 float 失败跳过分支经真实全图不可达：
    同流消费者 RiskStressTesterBody L5263 无防护 float 先抛
    ValueError 令整帧崩溃（本体的 try/except 防护构成同流不对称，
    呈报项见 b07-verdicts E 节），故不注入，仅覆盖两例安全跳过。
    """
    full_graph.submit(
        "position.snapshot", "Evt", "position.snapshot", "position.book",
        _ps(0, 1.2), ts=1.2,
    )
    full_graph.submit(
        "position.snapshot", "Evt", "position.snapshot", "position.book",
        {"cash": 100.0, "positions": {}, "realized": 0.0, "date": ""},
        ts=1.2,
    )
    full_graph.run(1)
    assert full_graph.body(BODY_ID).state == dict(INITIAL_STATE)
    assert full_graph.payloads("risk.drawdown_ctrl") == []
    assert full_graph.payloads("risk.alert") == []


def test_natural_flow_40f_second_source(full_graph):
    """【drawdown_ctrl｜用例｜合｜R-F04-164】40 帧自然流全量第二源。

    自然流锚点（探针 1/3，seed=7）：7 例快照、峰值 1000177.932639、
    净值 999863.037759、回撤 0.00031484、全程 watch 无建议。
    """
    full_graph.run(40)
    state = full_graph.body(BODY_ID).state
    assert state == dict(
        INITIAL_STATE,
        peak=1000177.932639,
        equity=999863.037759,
        drawdown=0.00031484,
        action="watch",
        updates=7,
        advisories=0,
    )
    assert full_graph.payloads("risk.drawdown_ctrl") == []
    assert full_graph.payloads("risk.alert") == []
    assert full_graph.pushed("risk.drawdown_ctrl") == 0
    assert full_graph.pushed("risk.alert") == 0
    records = _snapshot_records(full_graph)
    assert len(records) == 7
    (updates, advisories, peak, equity, drawdown, action,
     ctrl, alert) = _ctrl_second(records, _node()["params"])
    assert (updates, advisories) == (7, 0)
    assert (peak, equity, drawdown, action) == (
        1000177.932639, 999863.037759, 0.00031484, "watch"
    )
    assert (ctrl, alert) == ([], [])


def test_validation_direct_body_no_check():
    """【drawdown_ctrl｜用例｜反｜R-F04-164】直构无校验呈报项：阈值仅
    float 强转、无区间与一致性检查（体级防线缺位，依赖工厂）。"""
    negative = DrawdownControllerBody(reduce_threshold=-1.0)
    assert negative.reduce_threshold == -1.0
    inconsistent = DrawdownControllerBody(reduce_threshold=0.5,
                                          clear_threshold=0.1)
    assert inconsistent.reduce_threshold > inconsistent.clear_threshold
    coerced = DrawdownControllerBody(reduce_threshold="0.05")
    assert coerced.reduce_threshold == 0.05
    with pytest.raises(ValueError, match="could not convert string to float"):
        DrawdownControllerBody(reduce_threshold="x")


def test_validation_factory(make_graph):
    """【drawdown_ctrl｜用例｜反｜R-F04-164】DSL 工厂校验（ConfigError，
    消息与探针 2 S12 矩阵逐字一致）＋NaN 链式比较拦截对照。"""
    for key in ("reduce_threshold", "clear_threshold", "reduce_scale"):
        with pytest.raises(ConfigError) as excinfo:
            make_graph(dsl=dsl_variant(BODY_ID, params={key: "x"}))
        assert str(excinfo.value) == (
            "统一体 risk.drawdown_ctrl 的 %s 必须是数值: 'x'" % key
        )
    for bad in ({"reduce_threshold": 0.0},
                {"reduce_threshold": 0.2, "clear_threshold": 0.1},
                {"clear_threshold": 1.0}):
        with pytest.raises(ConfigError) as excinfo:
            make_graph(dsl=dsl_variant(BODY_ID, params=bad))
        assert str(excinfo.value) == (
            "回撤阈值需满足 0 < reduce <= clear < 1: risk.drawdown_ctrl"
        )
    for bad in ({"reduce_scale": 1.0}, {"reduce_scale": -0.1}):
        with pytest.raises(ConfigError) as excinfo:
            make_graph(dsl=dsl_variant(BODY_ID, params=bad))
        assert str(excinfo.value) == "减仓比例需在 [0, 1) 区间: risk.drawdown_ctrl"
    # 合法变体：阈值收紧
    graph = make_graph(
        dsl=dsl_variant(
            BODY_ID,
            params={"reduce_threshold": 0.03, "clear_threshold": 0.08},
        )
    )
    assert graph.body(BODY_ID).reduce_threshold == 0.03
    assert graph.body(BODY_ID).clear_threshold == 0.08
    # NaN 阈值：链式比较 0.0<nan 恒 False → 报区间错（与 gate
    # max_weight/drawdown limit 的单比较 NaN 通行形成对照）
    with pytest.raises(ConfigError) as excinfo:
        make_graph(
            dsl=dsl_variant(BODY_ID, params={"reduce_threshold": float("nan")})
        )
    assert str(excinfo.value) == (
        "回撤阈值需满足 0 < reduce <= clear < 1: risk.drawdown_ctrl"
    )


def test_determinism_replay(full_graph, make_graph):
    """【drawdown_ctrl｜用例｜合｜R-F04-164】确定性复跑等价（40 帧）。"""
    full_graph.run(40)
    assert full_graph.digest() == replay_digest(make_graph, BUSINESS_DSL, 40)
