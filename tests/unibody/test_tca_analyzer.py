# -*- coding: utf-8 -*-
"""tca_analyzer（交易成本分析）统一体完整测试——B11 metrics 域。

r_specific（task1/test-plan/type-coverage-map.json；docs/design-spec.md 唯一依据）：
- R-F04-209（交易成本分析：决策价对成交的累计成本 bp 报告）。
- §7 泛化池：GR-DOMAIN-metrics（14 R：R-F01-255、R-F02-170/266/271/273/
  274、R-F04-131/207、R-F06-007/022/196/263、R-F07-112、R-F08-044）。

§1 真实配置：BUSINESS_DSL 节点 perf.tca（config/business_graph.py
    L1694-1702：operator、subscribe [order.intent, fill.report]、
    produce [perf.tca]、params {}）经 TYPE_FACTORIES 实例化
    TCAAnalyzerBody（bodies/business.py L7381-7486）。
§2 全系统上下文：full_graph（95 体，seed=7，真实 Engine/Bus/Trace/
    StateStore/Clock）40 帧自然流：信号→order.intent（15 消费者共享）→
    路由/撮合→fill.report（8 消费者共享）→ 本体双订阅配对 → perf.tca
    （无消费者——记录永 queued）。
§3 功能面：DSL 实例与 9 键初态、40 帧自然流 3 笔配对全量第二源
    （滑点=方向化价差×qty、累计口径、cost_bp 折算、决策价缓存原始值）、
    注入买卖双向滑点符号、缺决策价/零量/零价/零决策价不缓存全跳过
    （反；events 计数与 passed 计数分离）、stats() 口径（不含
    decision_price）、确定性复跑。

第二源纪律：期望值由本文件内联重实现（TCAAnalyzerBody._run 镜像：
    order.intent price>0 缓存 str(subject)→price 原始值；fill.report
    side 缺省 buy、qty/price/fee or-0 默认、reference<=0 或 qty<=0 或
    price<=0 跳过、unit_slip=price-ref（buy）/ref-price（else）、
    slip_cost/notional _round6、累计 _round6 后加、cost_bp=
    (slip+fees)/base×1e4 _round4（base<=0 为 0.0）、10 键载荷）独立
    复算；探针 2（task4/b11_probe2.py；输出 b11-probe2-out.txt
    L69-72/L124 逐位）独立标定双方吻合；绝不 import 被测实现求期望。
"""

import pytest

from bodies.business import TCAAnalyzerBody
from config.business_graph import BUSINESS_DSL
from conftest import replay_digest

BODY_ID = "perf.tca"
NODE_TYPE = "tca_analyzer"

INITIAL_STATE = {
    "decision_price": {},
    "trades": 0,
    "cumulative_slip": 0.0,
    "cumulative_fees": 0.0,
    "cumulative_notional": 0.0,
    "cost_bp": 0.0,
    "events": 0,
    "passed": 0,
}

# 共享流全量消费者（DSL subscribe 字段推导，探针 2 trace 交叉一致）
ORDER_INTENT_CONSUMERS = {
    "exec.analyzer", "exec.iceberg", "exec.pov", "exec.slippage",
    "exec.smart_router", "exec.twap", "exec.vwap", "order.algo_selector",
    "order.amender", "order.auditor", "order.prioritizer", "order.router",
    "order.splitter", "perf.tca", "risk.compliance_check",
}
FILL_REPORT_CONSUMERS = {
    "exec.analyzer", "exec.cost_model", "exec.fill_handler",
    "exec.slippage", "order.auditor", "order.state_tracker", "perf.tca",
    "view.dashboard",
}

# 40 帧自然流（探针 2 L114-116 决策价 / 撮合成交逐位）
_TS_NATURAL = 26.39999999999999
_NATURAL_INTENTS = [
    ("000001.SZ", 82.132899),
    ("000858.SZ", 94.773134),
    ("600000.SH", 88.105347),
]
_NATURAL_FILLS = [
    ("000001.SZ", "buy", 4, 82.173965, 0.098609),
    ("000858.SZ", "buy", 4, 94.820521, 0.113785),
    ("600000.SH", "buy", 4, 88.1494, 0.105779),
]


def _node():
    for node in BUSINESS_DSL["bodies"]:
        if node.get("id") == BODY_ID:
            return node
    raise AssertionError("DSL 缺少节点: %s" % BODY_ID)


def _r(value, digits=6):
    return round(float(value), int(digits))


def _mirror_tca(events):
    """第二源：逐位镜像 TCAAnalyzerBody._run（bodies/business.py L7410-7475）。

    events: [(kind, subject, payload, ts)] 投递序（批内 order.intent 流
    先于 fill.report 流——注册序）。返回 (state, out_payloads)。
    """
    state = {
        "decision_price": {}, "trades": 0, "cumulative_slip": 0.0,
        "cumulative_fees": 0.0, "cumulative_notional": 0.0, "cost_bp": 0.0,
        "events": 0, "passed": 0,
    }
    out = []
    for kind, subject, payload, ts in events:
        if kind == "order.intent":
            price = float(payload.get("price", 0.0) or 0.0)
            if price > 0.0:
                state["decision_price"][str(subject)] = price
            state["events"] += 1
            continue
        if kind != "fill.report":
            continue
        symbol = str(subject)
        side = str(payload.get("side") or "buy")
        qty = int(payload.get("qty", 0) or 0)
        price = float(payload.get("price", 0.0) or 0.0)
        fee = float(payload.get("fee", 0.0) or 0.0)
        reference = float(state["decision_price"].get(symbol, 0.0) or 0.0)
        if qty <= 0 or price <= 0.0 or reference <= 0.0:
            state["events"] += 1
            continue
        unit_slip = price - reference if side == "buy" else reference - price
        slip_cost = _r(unit_slip * qty)
        notional = _r(qty * price)
        state["trades"] += 1
        state["cumulative_slip"] = _r(state["cumulative_slip"] + slip_cost)
        state["cumulative_fees"] = _r(state["cumulative_fees"] + fee)
        state["cumulative_notional"] = _r(state["cumulative_notional"] + notional)
        base = float(state["cumulative_notional"])
        cost_bp = (
            _r(
                (state["cumulative_slip"] + state["cumulative_fees"]) / base * 1e4,
                4,
            )
            if base > 0.0
            else 0.0
        )
        state["cost_bp"] = cost_bp
        state["events"] += 1
        out.append({
            "slip_cost": slip_cost,
            "fee": fee,
            "notional": notional,
            "cost_bp": cost_bp,
            "trades": state["trades"],
            "cumulative_slip": state["cumulative_slip"],
            "cumulative_fees": state["cumulative_fees"],
            "cumulative_notional": state["cumulative_notional"],
            "as_of": _r(ts),
        })
        state["passed"] += 1
    return state, out


def _natural_events():
    events = [
        ("order.intent", subject, {"price": price}, _TS_NATURAL)
        for subject, price in _NATURAL_INTENTS
    ]
    events.extend(
        ("fill.report", subject,
         {"side": side, "qty": qty, "price": price, "fee": fee}, _TS_NATURAL)
        for subject, side, qty, price, fee in _NATURAL_FILLS
    )
    return events


def _intent_payload(subject, price, ts):
    """order.intent 自然 9 键形状（探针 2 L114 逐位）。"""
    return {
        "id": subject, "side": "buy", "qty": 4, "close_all": False,
        "target": 4, "current": 0, "weight": 0.2, "price": price, "ts": ts,
    }


def _fill_payload(subject, side, qty, price, fee, ts):
    """fill.report 自然 7 键形状（MatcherBody 口径）。"""
    return {
        "id": subject, "side": side, "qty": qty, "close_all": False,
        "price": price, "fee": fee, "ts": ts,
    }


def test_dsl_instance_and_wiring(full_graph):
    """【tca_analyzer｜用例｜合｜R-F04-209】DSL 实例、9 键初态与装配
    （order.intent 15 消费者 / fill.report 8 消费者双共享订阅）。"""
    node = _node()
    assert node == {
        "id": "perf.tca",
        "type": NODE_TYPE,
        "label": "交易成本分析",
        "role": "operator",
        "subscribe": ["order.intent", "fill.report"],
        "produce": ["perf.tca"],
        "params": {},
    }
    body = full_graph.body(BODY_ID)
    assert isinstance(body, TCAAnalyzerBody)
    assert body.id == BODY_ID
    assert body.subscribe == ["order.intent", "fill.report"]
    assert body.produce == ["perf.tca"]
    assert body.state == dict(INITIAL_STATE)

    assert set(full_graph.engine.subscription_table["order.intent"]) == (
        ORDER_INTENT_CONSUMERS
    )
    assert set(full_graph.engine.subscription_table["fill.report"]) == (
        FILL_REPORT_CONSUMERS
    )
    decl = next(s for s in BUSINESS_DSL["streams"] if s["name"] == "perf.tca")
    assert decl == {
        "name": "perf.tca",
        "schema": ["perf.tca"],
        "key": "subject",
        "order": "FIFO",
        "buffer": "Bounded",
        "semantics": "Snapshot",
        "capacity": 32,
    }


def test_natural_flow_three_trades_second_source(full_graph):
    """【tca_analyzer｜用例｜合｜R-F04-209】40 帧自然流 3 笔配对全量第二源：
    状态、3 perf.tca 载荷逐位＝内联镜像＝探针独立标定；perf.tca 无消费者
    ——3 件全 queued；stats() 不含 decision_price。"""
    full_graph.run(40)
    body = full_graph.body(BODY_ID)
    mirror_state, mirror_out = _mirror_tca(_natural_events())
    assert body.state == mirror_state
    assert body.state == {
        "decision_price": {
            "000001.SZ": 82.132899, "000858.SZ": 94.773134,
            "600000.SH": 88.105347,
        },
        "trades": 3,
        "cumulative_slip": 0.530024,
        "cumulative_fees": 0.318173,
        "cumulative_notional": 1060.575544,
        "cost_bp": 7.9975,
        "events": 6,
        "passed": 3,
    }
    payloads = full_graph.payloads("perf.tca")
    assert payloads == mirror_out
    # 探针独立标定（b11-probe2-out.txt L70-72 逐位）
    assert payloads[0] == {
        "slip_cost": 0.164264, "fee": 0.098609, "notional": 328.69586,
        "cost_bp": 7.9975, "trades": 1, "cumulative_slip": 0.164264,
        "cumulative_fees": 0.098609, "cumulative_notional": 328.69586,
        "as_of": 26.4,
    }
    assert payloads[2] == {
        "slip_cost": 0.176212, "fee": 0.105779, "notional": 352.5976,
        "cost_bp": 7.9975, "trades": 3, "cumulative_slip": 0.530024,
        "cumulative_fees": 0.318173, "cumulative_notional": 1060.575544,
        "as_of": 26.4,
    }
    # stats() 7 键（不含 decision_price）
    assert body.stats() == {
        "trades": 3,
        "cumulative_slip": 0.530024,
        "cumulative_fees": 0.318173,
        "cumulative_notional": 1060.575544,
        "cost_bp": 7.9975,
        "events": 6,
        "passed": 3,
    }
    # perf.tca 无消费者：3 件全 queued、bodies 恒空
    records = full_graph.trace_events("perf.tca")
    assert len(records) == 3
    assert all(record["status"] == "queued" for record in records)
    assert all(record["bodies"] == [] for record in records)
    assert full_graph.pushed("perf.tca") == 3


def test_injected_buy_and_sell_slip_signs(full_graph):
    """【tca_analyzer｜用例｜正｜R-F04-209】注入配对：买单滑点
    (fill-decision)×qty 为正、卖单反向 (decision-fill)×qty；cost_bp
    累计口径；镜像独立复算（自然流仅 buy，卖向由注入覆盖）。

    注入设计：order.intent 与 fill.report 同帧批注入——批内 order.intent
    流注册序（DSL 流表第 6）先于 fill.report（第 7），同一 _run 批内
    先缓存决策价再配对成交；订单管线（order.router→exec.matcher，
    bodies/business.py L8746/L8787）的撮合回填最晚 2 帧后到达，断言
    在其到达前停帧，管线回填不进入被测状态。
    """
    full_graph.run(8)
    # f9 批：TST1 买——决策 10.0 → 成交 10.5，滑点 (10.5-10.0)×4=2.0
    full_graph.submit("order.intent", "Evt", "order.intent", "TST1",
                      _intent_payload("TST1", 10.0, 9.6), ts=9.6)
    full_graph.submit("fill.report", "Evt", "fill.report", "TST1",
                      _fill_payload("TST1", "buy", 4, 10.5, 0.1, 9.6), ts=9.6)
    full_graph.run(1)  # f9：缓存决策价（events 1）→ 同批配对成交 1（P1）
    body = full_graph.body(BODY_ID)
    assert body.state["events"] == 2
    assert body.state["trades"] == 1
    assert body.state["passed"] == 1

    # f10 批：TST2 卖——决策 20.0 → 成交 19.0，滑点 (20.0-19.0)×3=3.0
    full_graph.submit("order.intent", "Evt", "order.intent", "TST2",
                      _intent_payload("TST2", 20.0, 10.8), ts=10.8)
    full_graph.submit("fill.report", "Evt", "fill.report", "TST2",
                      _fill_payload("TST2", "sell", 3, 19.0, 0.2, 10.8), ts=10.8)
    full_graph.run(1)  # f10：缓存（events 3）→ 同批配对成交 2（P2）

    events = [
        ("order.intent", "TST1", {"price": 10.0}, 9.6),
        ("fill.report", "TST1",
         {"side": "buy", "qty": 4, "price": 10.5, "fee": 0.1}, 9.6),
        ("order.intent", "TST2", {"price": 20.0}, 10.8),
        ("fill.report", "TST2",
         {"side": "sell", "qty": 3, "price": 19.0, "fee": 0.2}, 10.8),
    ]
    mirror_state, mirror_out = _mirror_tca(events)
    assert body.state == mirror_state
    payloads = full_graph.payloads("perf.tca")
    assert payloads == mirror_out
    assert payloads[0] == {
        "slip_cost": 2.0, "fee": 0.1, "notional": 42.0, "cost_bp": 500.0,
        "trades": 1, "cumulative_slip": 2.0, "cumulative_fees": 0.1,
        "cumulative_notional": 42.0, "as_of": 9.6,
    }
    # 卖向滑点：3.0；累计 5.0；cost_bp=(5.0+0.3)/99.0×1e4=535.3535
    assert payloads[1] == {
        "slip_cost": 3.0, "fee": 0.2, "notional": 57.0, "cost_bp": 535.3535,
        "trades": 2, "cumulative_slip": 5.0, "cumulative_fees": 0.3,
        "cumulative_notional": 99.0, "as_of": 10.8,
    }
    assert body.state["decision_price"] == {"TST1": 10.0, "TST2": 20.0}
    assert body.state["events"] == 4
    assert body.state["passed"] == 2



def test_skips_fill_without_reference_or_bad_qty_price(full_graph):
    """【tca_analyzer｜用例｜反｜R-F04-209】配对跳过契约（L7430-7433）：
    无决策价 / qty<=0 / price<=0 不入配对（trades/passed 不动、无产出），
    events 仍计数；决策价 price<=0 不缓存（L7416-7418）。同帧批注入，
    断言停帧于订单管线撮合回填到达前。"""
    full_graph.run(8)
    # f9 批：fill TSTX（无决策价）＋ intent TSTZ price=0（不缓存）＋
    # fill TSTZ（仍无参考价）——批内 order.intent 流先投递
    full_graph.submit("fill.report", "Evt", "fill.report", "TSTX",
                      _fill_payload("TSTX", "buy", 4, 10.0, 0.1, 9.6), ts=9.6)
    full_graph.submit("order.intent", "Evt", "order.intent", "TSTZ",
                      _intent_payload("TSTZ", 0.0, 9.6), ts=9.6)
    full_graph.submit("fill.report", "Evt", "fill.report", "TSTZ",
                      _fill_payload("TSTZ", "buy", 4, 10.0, 0.1, 9.6), ts=9.6)
    full_graph.run(1)
    body = full_graph.body(BODY_ID)
    assert body.state["events"] == 3
    assert body.state["trades"] == 0
    assert body.state["passed"] == 0
    assert body.state["decision_price"] == {}  # TSTZ price=0 不缓存

    # f10 批：intent TSTQ（缓存）＋ fill TSTQ qty=0（跳过）＋
    # fill TSTR price=0（跳过）
    full_graph.submit("order.intent", "Evt", "order.intent", "TSTQ",
                      _intent_payload("TSTQ", 12.0, 10.8), ts=10.8)
    full_graph.submit("fill.report", "Evt", "fill.report", "TSTQ",
                      _fill_payload("TSTQ", "buy", 0, 10.0, 0.1, 10.8), ts=10.8)
    full_graph.submit("fill.report", "Evt", "fill.report", "TSTR",
                      _fill_payload("TSTR", "buy", 4, 0.0, 0.1, 10.8), ts=10.8)
    full_graph.run(1)
    assert body.state["events"] == 6
    assert body.state["trades"] == 0
    assert body.state["passed"] == 0
    assert body.state["decision_price"] == {"TSTQ": 12.0}
    assert body.state["cumulative_slip"] == 0.0
    assert body.state["cumulative_fees"] == 0.0
    assert body.state["cumulative_notional"] == 0.0
    assert body.state["cost_bp"] == 0.0
    assert full_graph.payloads("perf.tca") == []
    assert full_graph.pushed("perf.tca") == 0



def test_determinism_replay(full_graph, make_graph):
    """【tca_analyzer｜用例｜合｜R-F01-071 复跑等价泛化】40 帧复跑全状态
    sha256 摘要等价（GR-DOMAIN-metrics 泛化池）。"""
    full_graph.run(40)
    assert replay_digest(make_graph, BUSINESS_DSL, 40) == full_graph.digest()
