# -*- coding: utf-8 -*-
"""attribution（持仓归因）统一体完整测试——B11 metrics 域。

r_specific（task1/test-plan/type-coverage-map.json；docs/design-spec.md 唯一依据）：
- R-F04-208（持仓归因：敞口计算并转入绩效）。
- §7 泛化池：GR-DOMAIN-metrics（14 R：R-F01-255、R-F02-170/266/271/273/
  274、R-F04-131/207、R-F06-007/022/196/263、R-F07-112、R-F08-044）＋
  GR-CONTAINER（position.attribution role=container 仅注记——
  config/graph.py L3168 只折叠 node["container"] 键，role 注记不展开
  子体；引擎侧即 AttributionBody 本体）。

§1 真实配置：BUSINESS_DSL 节点 position.attribution（config/business_graph.py
    L1887-1894：role container 仅注记、无 params、subscribe
    [position.snapshot]、produce [metrics.update]）经 TYPE_FACTORIES 实例化
    AttributionBody（bodies/business.py L9111-9172）。
§2 全系统上下文：full_graph（95 体，seed=7，真实 Engine/Bus/Trace/StateStore/
    Clock）40 帧自然流：position.book→position.snapshot（9 消费者共享）→
    本体→metrics.update（唯一消费者 metrics.performance）。
§3 功能面：DSL 实例与初态（updates 0/last {}）、40 帧自然流 7 更新全量
    第二源（敞口=Σ int(qty)×float(last_price) 内联复算、7 键
    metrics.update 载荷、6 processed+1 queued）、空持仓/缺键全默认 0
    （反；无跳过条件——每事件必 updates+1）、行级缺键默认、E-1 连带
    修复回归（equity 非数值 "x" 防护跳过：引擎调用形态 body.fn 直调，
    见 test_nonnumeric_equity_skipped）、stats() 口径、确定性复跑。

第二源纪律：期望值由本文件内联重实现（AttributionBody._run 镜像：
    positions 默认 {}、敞口行级 int(qty,0)×float(last_price,0.0)、
    cash/equity/realized/turnover float(... or 0.0)、7 键载荷
    date=str(payload.get("date") or "")、ts=float(event.ts)、
    last 仅 {equity, exposure} 两键）独立复算；探针 2
    （task4/b11_probe2.py；输出 b11-probe2-out.txt L26-42 逐位）独立
    标定双方吻合；绝不 import 被测实现求期望。
"""

import pytest

from bodies.business import AttributionBody
from config.business_graph import BUSINESS_DSL
from conftest import replay_digest
from engine.envelope import new_event

BODY_ID = "position.attribution"
NODE_TYPE = "attribution"

INITIAL_STATE = {"updates": 0, "last": {}}

POSITION_SNAPSHOT_CONSUMERS = {
    "portfolio.target_position", "risk.stress_test", "position.margin",
    "position.reconciler", "position.corporate_action",
    "position.multi_account", "risk.drawdown_ctrl", "position.attribution",
    "metrics.performance",
}

# 40 帧自然流 7 快照（探针 2 L27-33 逐位）：ts、权益、三持仓 last_price
# （qty 全 4；cash 恒 998939.106283、realized 0.0、turnover 1060.575544、
# date ""——无后续成交）
_NATURAL_SNAPSHOTS = [
    (26.39999999999999, 999999.681827, [82.173965, 94.820521, 88.1494]),
    (29.99999999999999, 999286.815239, [26.473001, 39.794847, 20.659391]),
    (32.39999999999999, 1000177.932639, [147.318137, 72.40102, 89.987432]),
    (33.599999999999994, 999686.188011, [33.569843, 89.47124, 63.729349]),
    (36.0, 999491.512887, [20.2728, 26.871358, 90.957493]),
    (38.400000000000006, 999944.897103, [57.425848, 143.65564, 50.366217]),
    (40.80000000000001, 999863.037759, [92.477992, 109.723811, 28.781066]),
]

# 探针独立标定的敞口序列（b11-probe2-out.txt L36-42 exposure 逐位）
_NATURAL_EXPOSURES = [
    1060.575544, 347.708956, 1238.826356, 747.081728, 552.406604,
    1005.79082, 923.931476,
]


def _node():
    for node in BUSINESS_DSL["bodies"]:
        if node.get("id") == BODY_ID:
            return node
    raise AssertionError("DSL 缺少节点: %s" % BODY_ID)


def _r(value, digits=6):
    return round(float(value), int(digits))


def _mirror_attribution(snapshots):
    """第二源：逐位镜像 AttributionBody._run（bodies/business.py L9125-9161）。

    snapshots: [(ts, equity, last_prices)]（快照序，qty 全 4、cash/realized/
    turnover/date 自然流恒值）。返回 (state, updates)。
    """
    state = {"updates": 0, "last": {}}
    updates = []
    for ts, equity, prices in snapshots:
        exposure = sum(4 * float(price) for price in prices)
        state["updates"] += 1
        state["last"] = {"equity": _r(equity), "exposure": _r(exposure)}
        updates.append({
            "equity": _r(equity),
            "cash": _r(998939.106283),
            "exposure": _r(exposure),
            "realized": _r(0.0),
            "turnover": _r(1060.575544),
            "date": "",
            "ts": ts,
        })
    return state, updates


def test_dsl_instance_and_wiring(full_graph):
    """【attribution｜用例｜合｜R-F04-208】DSL 实例、初态与装配（GR-CONTAINER
    注记：role=container 仅标签，无 node["container"] 键、不展开子体）。"""
    node = _node()
    assert node == {
        "id": "position.attribution",
        "type": NODE_TYPE,
        "label": "持仓归因",
        "role": "container",  # 仅注记（config/graph.py L3168 只折叠 container 键）
        "subscribe": ["position.snapshot"],
        "produce": ["metrics.update"],
    }
    assert "params" not in node
    assert "container" not in node  # 注记型 container：引擎侧即本体

    body = full_graph.body(BODY_ID)
    assert isinstance(body, AttributionBody)
    assert body.id == BODY_ID
    assert body.subscribe == ["position.snapshot"]
    assert body.produce == ["metrics.update"]
    assert body.state == dict(INITIAL_STATE)

    # 装配：9 消费者共享流；产出流唯一消费者 metrics.performance
    assert set(full_graph.engine.subscription_table["position.snapshot"]) == (
        POSITION_SNAPSHOT_CONSUMERS
    )
    assert full_graph.engine.subscription_table["metrics.update"] == [
        "metrics.performance",
    ]
    for name in ("position.snapshot", "metrics.update"):
        decl = next(s for s in BUSINESS_DSL["streams"] if s["name"] == name)
        assert decl["buffer"] == "Bounded"
        assert decl["capacity"] == 64
        assert decl["semantics"] == "Snapshot"


def test_natural_flow_second_source(full_graph):
    """【attribution｜用例｜合｜R-F04-208】40 帧自然流 7 更新：状态、
    7 metrics.update 载荷逐位＝内联镜像；敞口序列＝探针独立标定；
    末件悬空 queued（6 processed+1 queued）。"""
    full_graph.run(40)
    body = full_graph.body(BODY_ID)
    mirror_state, mirror_updates = _mirror_attribution(_NATURAL_SNAPSHOTS)
    assert body.state == mirror_state
    assert body.state["updates"] == 7
    assert body.state["last"] == {
        "equity": 999863.037759,
        "exposure": 923.931476,
    }

    updates = full_graph.payloads("metrics.update")
    assert updates == mirror_updates
    # 敞口第二源：Σ 4×last_price 逐位＝探针标定（L36-42）
    assert [u["exposure"] for u in updates] == _NATURAL_EXPOSURES
    assert updates[-1] == {
        "equity": 999863.037759,
        "cash": 998939.106283,
        "exposure": 923.931476,
        "realized": 0.0,
        "turnover": 1060.575544,
        "date": "",
        "ts": 40.80000000000001,
    }
    # stats() 口径（L9164-9172）
    assert body.stats() == {
        "updates": 7,
        "last": {"equity": 999863.037759, "exposure": 923.931476},
    }

    # trace：7 件（6 processed 直投 metrics.performance + 1 queued 悬空末件）
    records = full_graph.trace_events("metrics.update")
    assert len(records) == 7
    processed = [r for r in records if r["status"] == "processed"]
    assert len(processed) == 6
    assert all(r["bodies"] == ["metrics.performance"] for r in processed)
    assert records[-1]["status"] == "queued"  # mu7 f40 产出未及投递
    assert records[-1]["bodies"] == []
    assert full_graph.pushed("metrics.update") == 7


def test_empty_positions_and_missing_keys_default_zero(full_graph):
    """【attribution｜用例｜反｜R-F04-208】反例默认：空 positions → 敞口
    0.0；整载荷缺键 → 全默认 0（无跳过条件——每事件必 updates+1 并
    照常产出 7 键载荷，L9128-9139 无 continue）。"""
    full_graph.run(8)
    # 空 positions → 敞口 0
    full_graph.submit("position.snapshot", "Evt", "position.snapshot",
                      "position.book",
                      {"cash": 100.0, "positions": {}, "equity": 100.0,
                       "realized": 0.0, "turnover": 0.0, "date": ""}, ts=9.6)
    full_graph.run(1)
    body = full_graph.body(BODY_ID)
    assert body.state["updates"] == 1
    assert body.state["last"] == {"equity": 100.0, "exposure": 0.0}

    # 整载荷 {} → 全默认 0；仍 updates+1 且照常产出
    full_graph.submit("position.snapshot", "Evt", "position.snapshot",
                      "position.book", {}, ts=10.8)
    full_graph.run(1)
    assert body.state["updates"] == 2
    assert body.state["last"] == {"equity": 0.0, "exposure": 0.0}
    updates = full_graph.payloads("metrics.update")
    assert updates[-1] == {
        "equity": 0.0, "cash": 0.0, "exposure": 0.0, "realized": 0.0,
        "turnover": 0.0, "date": "", "ts": 10.8,
    }


def test_position_rows_default_qty_and_price(full_graph):
    """【attribution｜用例｜反｜R-F04-208】行级缺键默认：qty 缺省 0 /
    last_price 缺省 0.0 → 敞口只计完整行（int(0)×float(0.0) 语义，
    L9131-9134）。"""
    full_graph.run(8)
    full_graph.submit("position.snapshot", "Evt", "position.snapshot",
                      "position.book",
                      {"cash": 0.0,
                       "positions": {
                           "A": {"qty": 3, "last_price": 10.0},
                           "B": {},
                           "C": {"last_price": 5.0},
                           "D": {"qty": 2},
                       },
                       "equity": 30.0, "realized": 0.0, "turnover": 0.0},
                      ts=9.6)
    full_graph.run(1)
    body = full_graph.body(BODY_ID)
    assert body.state["updates"] == 1
    # 3×10.0 + 0×0.0 + 0×5.0 + 2×0.0 = 30.0
    assert body.state["last"] == {"equity": 30.0, "exposure": 30.0}
    updates = full_graph.payloads("metrics.update")
    assert updates[-1]["exposure"] == 30.0


def test_nonnumeric_equity_skipped(full_graph):
    """【attribution｜用例｜反｜R-F04-208】E-1 连带修复回归（任务11 R4
    批准，同流防护对称）：equity 非数值（"x"）快照经引擎调用形态
    body.fn(body.state, [evt])（engine/core.py L278）直调——修复前
    float() 抛 ValueError 崩整帧；修复后跳过该事件：不抛异常、
    updates/last 零增量、不产 metrics.update；正常快照路径回归逐位
    不变。

    对照 L9128-9139 的语义边界：缺 equity 键/数值 0 照常 updates+1
    （默认 0 语义，无跳过），仅不可解析（"x"）跳过。
    """
    full_graph.run(8)
    body = full_graph.body(BODY_ID)
    assert body.state["updates"] == 0
    assert body.state["last"] == {}
    bad = new_event(
        "Evt", "position.snapshot", "position.book",
        {"cash": 100.0, "positions": {}, "equity": "x",
         "realized": 0.0, "turnover": 0.0, "date": ""},
        {"body": "test.inject"},
        ts=9.6,
    )
    new_state, out_events = body.fn(body.state, [bad])  # 修复前此处 ValueError
    assert new_state["updates"] == 0  # 跳过：零状态增量
    assert new_state["last"] == {}
    assert out_events == []  # 不产 metrics.update
    assert body.state["updates"] == 0  # 直调不回写真图状态（deepcopy 语义）
    # 正常路径回归：数值 equity 快照照常 updates+1＋7 键载荷逐位
    full_graph.submit("position.snapshot", "Evt", "position.snapshot",
                      "position.book",
                      {"cash": 100.0, "positions": {}, "equity": 100.0,
                       "realized": 0.0, "turnover": 0.0, "date": ""}, ts=10.8)
    full_graph.run(1)
    assert body.state["updates"] == 1
    assert body.state["last"] == {"equity": 100.0, "exposure": 0.0}
    updates = full_graph.payloads("metrics.update")
    assert updates[-1] == {
        "equity": 100.0, "cash": 100.0, "exposure": 0.0, "realized": 0.0,
        "turnover": 0.0, "date": "", "ts": 10.8,
    }


def test_determinism_replay(full_graph, make_graph):
    """【attribution｜用例｜合｜R-F01-071 复跑等价泛化】40 帧复跑全状态
    sha256 摘要等价（GR-DOMAIN-metrics 泛化池）。"""
    full_graph.run(40)
    assert replay_digest(make_graph, BUSINESS_DSL, 40) == full_graph.digest()
