# -*- coding: utf-8 -*-
"""PositionLedgerBody（持仓簿 position.book）统一体完备性测试。

R-F01-177：「池：候选/入池/停留/离开。持仓簿：开仓/减仓/平仓。」
R-F04-195：「成交后更新持仓、计算盈亏、管理资金。」
R-F04-202：「拆股后持仓数量要变，分红后现金要增加。」
R-F10-018：「持仓簿                统一体              池角色」

覆盖 R-ID：R-F01-177、R-F04-159/173/195/196/197/198/202/203/250、
R-F10-018（F-POS-1 持仓跟踪、F-POS-2 成本基础 avg/fifo/lifo、
F-POS-3 盈亏、F-POS-7 公司行为落账、F-POS-8 持仓快照）。

§1 真实配置
- DSL 节点（config/business_graph.py）：id=position.book，
  type=position_ledger，label=持仓簿，role=pool，
  subscribe=[position.update, market.bar.clean,
  position.adjustment.delay]（G4 闭环第三订阅），
  produce=[position.snapshot]，params={cost_method: "avg"}（无 cash
  → 工厂默认 1000000.0）。
- 工厂（config/graph.py _factory_position_ledger L2711-2728）：
  cash=_require_float(params, "cash", body_id, 1000000.0)（数值字
  符串静默强转）；cash<=0 → ConfigError「持仓簿初始现金必须为正:
  %s」；cost_method=str(params.get("cost_method") or "avg")（空串静
  默回默认 avg）；ctor ValueError → ConfigError「持仓簿 %s 配置非
  法: %s」。
- 类（bodies/business.py L8988-9310）：COST_METHODS=("avg","fifo",
  "lifo")；坏方法 → ValueError「成本方法必须是 avg/fifo/lifo: %r」；
  state 11 键 {cash, cost_method, positions, lots, realized,
  turnover, updates, marks, last_date, dividends, adjustments}；
  _run 调整分支 L9087-9128（market.bar.clean 之后、fill 之前）。

§2 全系统上下文
- 引擎每流每迭代一次 fn 调用；一次调用 changed 才产至多一件快照；
  产出下一迭代投递（60f 首件投递迭代 30，末件 60）。
- 自然流：26f 全惰性（40 根 bar 已达簿但零持仓零盯市零快照）；60f
  三笔买入同批投递（exec.fill_handler，iter29）→ 1 件快照，其后
  16 批盯市（每批 3 行）→ 17 件；G4 闭环后另有 6 件公司行为调整
  落账（corp → delay1 → position.adjustment.delay，每件触发一次
  再快照）→ 共 21 件、marks=48、adjustments=6、dividends=0.0
  （自然 60f 无分红事件，末态三行全退市归零）。
- G4 调整环：position.book → position.snapshot →
  position.corporate_action → position.adjustment → delay1 →
  position.book（2 跳环以帧批延迟体破，DS-CYCLE-01）；尾批滞留怪
  癖：delay1 是事件驱动帧批释放（bodies/delay.py：入缓冲后须等
  下一批到达才弹最旧批），自然 60f corp 产 7 件只落 6 件（末件
  @57.6 滞留缓冲，T7「40 帧内尾批滞留不入账」同构）。
- position.update 同流消费者：risk.drawdown（只累计 qty*price）、
  exec.fill_handler.delay1（环延迟体：缓冲透传不入账；任务 7 §②#1
  后意图生成改订 position.update.delay）——数值注入不影响本账本断言；
  market.bar.clean 字符串 close 会先击穿兄弟体（business.py L2308
  无 try/except），反例只用数值非法值（0.0/-5.0）。

§3 功能面
- 开仓（买）/减仓（卖）/平仓（close_all、qty=0 清行、avg_cost 归
  零、lots 置空）生命周期（R-F01-177）；
- 成本方法（F-POS-2）：avg 加权平均（lots 不随部分平仓消减）、
  fifo/lifo 分层结转、平后余批重算 avg_cost；
- 已实现盈亏/现金/换手（F-POS-3）：cash 每步 _round(6)；
- 公司行为落账（F-POS-7）：dividend 只加现金+dividends 累计、
  split qty/成本/lots/盯市价同比例缩放（调整瞬间权益不变）、
  delisting 归零+lots 清、未知动作不入账、尾批滞留怪癖；
- bar 盯市（F-POS-8）：已知行 marks++、未知符号忽略、close<=0 跳
  过、date[:10] 截断进快照 date；
- 超卖钳制：close_qty=min(|signed|, old_qty) 只平到持仓量，但
  turnover 记全量请求名义 abs(signed)*price（怪癖：买 2 卖 5 →
  turnover 80=20+60 而现金只 +24）——按实际行为断言并记 verdicts。

第二源纪律：自然 60f 以独立重放（_replay 按 (iteration, 流序,
seq) 分组镜像 _run 全语义，含 G4 调整分支）比对全部 21 件快照载荷
与末态；注入场景同样以重放比对；常量锚点取自 g4-probe-out.json
（真实引擎一次校准，2026-12-12；早期 b06_probe10_out.json 锚点因
G4 闭环整体迁移）。
"""
import copy

import pytest

from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError
from conftest import dsl_variant, replay_digest

BODY_ID = "position.book"

_NODE = {
    "id": "position.book",
    "type": "position_ledger",
    "label": "持仓簿",
    "role": "pool",
    "subscribe": ["position.update", "market.bar.clean",
                  "position.adjustment.delay"],
    "produce": ["position.snapshot"],
    "params": {"cost_method": "avg"},
}

# 自然 60f 锚点（b06_probe10_out.json，真实引擎校准）
_NATURAL60_FIRST = {
    "cash": 998939.106283,
    "positions": {
        "000001.SZ": {"qty": 4, "avg_cost": 82.173965, "last_price": 82.173965, "realized": 0.0},
        "000858.SZ": {"qty": 4, "avg_cost": 94.820521, "last_price": 94.820521, "realized": 0.0},
        "600000.SH": {"qty": 4, "avg_cost": 88.1494, "last_price": 88.1494, "realized": 0.0},
    },
    "equity": 999999.681827,
    "realized": 0.0,
    "turnover": 1060.575544,
    "date": "",
}
_NATURAL60_STATS = {
    "updates": 3,
    "marks": 48,
    "positions": 3,
    "cash": 998939.106283,
    "equity": 998939.106283,
    "realized": 0.0,
    "turnover": 1060.575544,
    "dividends": 0.0,
    "adjustments": 6,
}
# G4 闭环：末态三行全退市归零、lots 全清（g4-probe-out.json）
_NATURAL60_LOTS = {}

_STREAM_ORDER = {
    "market.bar.clean": 0,
    "position.update": 1,
    "position.adjustment": 2,
}


def _r(value):
    """镜像 bodies/business.py L30 _round（round(float(v), 6)）。"""
    return round(float(value), 6)


def _node():
    for node in BUSINESS_DSL["bodies"]:
        if node.get("id") == BODY_ID:
            return node
    raise AssertionError("DSL 缺少节点 %s" % BODY_ID)


def _update(graph, sym, signed_qty, price, fee=0.0, close_all=False):
    """注入一笔成交回写（形状对齐自然 exec.fill_handler 产出）。"""
    return graph.submit(
        "position.update",
        "Evt",
        "position.update",
        sym,
        {
            "id": sym,
            "side": "buy" if signed_qty > 0 else "sell",
            "qty": abs(signed_qty),
            "signed_qty": signed_qty,
            "price": price,
            "fee": fee,
            "close_all": close_all,
        },
    )


def _bar(graph, sym, close, date=None):
    """注入一根盯市 bar（数值 close，字符串 close 会击穿兄弟体）。"""
    payload = {"id": sym, "close": close}
    if date is not None:
        payload["date"] = date
    return graph.submit("market.bar.clean", "Evt", "market.bar.clean", sym, payload)


def _corp_action(graph, sym, payload):
    """注入公司行为公告（形状对齐自然日历 data.corporate_action 产出）。"""
    return graph.submit(
        "data.corporate_action", "Evt", "data.corporate_action", sym, payload)


def _release_trigger(graph):
    """注入一件未知动作调整直达 delay1 输入流。

    delay1 是事件驱动帧批释放（bodies/delay.py：入缓冲后须等下一
    批到达才弹最旧批），单件调整会滞留缓冲；此触发批使真实调整批
    出缓冲落账。触发批本身滞留缓冲且即便落账也是未知动作不入账。
    """
    return graph.submit(
        "position.adjustment",
        "Evt",
        "position.adjustment",
        "REL.SZ",
        {"action": "release", "old_qty": 0, "new_qty": 0,
         "old_cost": 0.0, "new_cost": 0.0, "cash_delta": 0.0,
         "as_of": 0.0},
    )


def _snaps(graph):
    return [
        dict(record["envelope"]["payload"])
        for record in graph.events_of_body(BODY_ID, "position.snapshot")
    ]


def _delivered(graph):
    """账本实际收到的 bar/update/adjustment 记录，按 (iteration, 流序, seq) 排序。"""
    records = []
    for kind in _STREAM_ORDER:
        for record in graph.trace_events(kind=kind, status="processed"):
            if BODY_ID in (record.get("bodies") or []):
                records.append(record)
    records.sort(
        key=lambda r: (
            int(r.get("iteration") or 0),
            _STREAM_ORDER[r["envelope"]["kind"]],
            int(r["envelope"]["seq"]),
        )
    )
    return records


def _close_lots(lots, close_qty, price, fallback_cost, method):
    """镜像 _close_lots（L8947-8970）：fifo/lifo 分层结转。"""
    remaining = [dict(lot) for lot in lots]
    if method == "lifo":
        remaining.reverse()
    gain = 0.0
    left = int(close_qty)
    while left > 0 and remaining:
        lot = remaining[0]
        take = min(left, int(lot["qty"]))
        gain += take * (price - float(lot["price"]))
        lot["qty"] = int(lot["qty"]) - take
        left -= take
        if lot["qty"] == 0:
            remaining.pop(0)
    if left > 0:
        gain += left * (price - float(fallback_cost))
    if method == "lifo":
        remaining.reverse()
    return gain, remaining


def _replay(records, cost_method="avg", initial_cash=1000000.0):
    """独立第二源：按 (iteration, 流) 分组镜像 _run（L9064-9227）全语义
    （含 G4 调整分支 L9087-9128：dividend/split/delisting/未知跳过）。"""
    state = {
        "cash": float(initial_cash),
        "cost_method": cost_method,
        "positions": {},
        "lots": {},
        "realized": 0.0,
        "turnover": 0.0,
        "updates": 0,
        "marks": 0,
        "last_date": "",
        "dividends": 0.0,
        "adjustments": 0,
    }
    positions = state["positions"]
    lots_map = state["lots"]
    groups = {}
    for record in records:
        env = record["envelope"]
        key = (int(record.get("iteration") or 0), _STREAM_ORDER[env["kind"]])
        groups.setdefault(key, []).append(record)
    snapshots = []
    for key in sorted(groups):
        changed = False
        for record in groups[key]:
            env = record["envelope"]
            payload = env["payload"] or {}
            entity_id = str(payload.get("id") or env["subject"])
            if env["kind"] == "market.bar.clean":
                close = float(payload.get("close", 0.0) or 0.0)
                if close <= 0.0:
                    continue
                if payload.get("date"):
                    state["last_date"] = str(payload["date"])[:10]
                row = positions.get(entity_id)
                if row is not None:
                    row = dict(row)
                    row["last_price"] = _r(close)
                    positions[entity_id] = row
                    state["marks"] += 1
                    changed = True
                continue
            if env["kind"] == "position.adjustment":
                action = str(payload.get("action") or "")
                sym = str(env["subject"])
                row = positions.setdefault(
                    sym, {"qty": 0, "avg_cost": 0.0, "last_price": 0.0})
                if action == "dividend":
                    cash_delta = float(payload.get("cash_delta", 0.0) or 0.0)
                    state["cash"] = _r(state["cash"] + cash_delta)
                    state["dividends"] = _r(state["dividends"] + cash_delta)
                elif action == "split":
                    old_qty = int(row.get("qty", 0) or 0)
                    new_qty = int(payload.get("new_qty", old_qty) or 0)
                    new_cost = float(
                        payload.get("new_cost", row.get("avg_cost", 0.0)) or 0.0)
                    if old_qty > 0 and new_qty > 0:
                        ratio = new_qty / old_qty
                        for lot in lots_map.get(sym, []):
                            lot["qty"] = int(round(
                                float(lot.get("qty", 0) or 0) * ratio))
                            lot["price"] = _r(
                                float(lot.get("price", 0.0) or 0.0) / ratio)
                        row["last_price"] = _r(
                            float(row.get("last_price", 0.0) or 0.0) / ratio)
                    row["qty"] = new_qty
                    row["avg_cost"] = _r(new_cost)
                elif action == "delisting":
                    row["qty"] = 0
                    row["avg_cost"] = 0.0
                    row["last_price"] = 0.0
                    lots_map.pop(sym, None)
                else:
                    continue  # 未知调整动作不入账
                state["adjustments"] += 1
                changed = True
                continue
            signed = int(payload.get("signed_qty", 0) or 0)
            price = float(payload.get("price", 0.0) or 0.0)
            fee = float(payload.get("fee", 0.0) or 0.0)
            close_all = bool(payload.get("close_all"))
            row = dict(
                positions.get(entity_id)
                or {"qty": 0, "avg_cost": 0.0, "last_price": 0.0, "realized": 0.0}
            )
            old_qty = int(row.get("qty", 0))
            if close_all:
                signed = -old_qty if old_qty > 0 else 0
                if signed == 0:
                    continue
            if signed == 0 or price <= 0.0:
                continue
            notional = abs(signed) * price
            if signed > 0:
                total_qty = old_qty + signed
                avg_cost = (
                    (old_qty * float(row.get("avg_cost", 0.0)) + signed * price) / total_qty
                    if total_qty > 0
                    else price
                )
                row["qty"] = total_qty
                row["avg_cost"] = _r(avg_cost)
                lots = [dict(lot) for lot in (lots_map.get(entity_id) or [])]
                lots.append({"qty": signed, "price": _r(price)})
                lots_map[entity_id] = lots
                state["cash"] = _r(state["cash"] - notional - fee)
            else:
                close_qty = min(abs(signed), old_qty)
                if close_qty <= 0:
                    continue
                if cost_method == "avg":
                    profit = close_qty * (price - float(row.get("avg_cost", 0.0))) - fee
                else:
                    gain, remaining = _close_lots(
                        lots_map.get(entity_id) or [],
                        close_qty,
                        price,
                        float(row.get("avg_cost", 0.0)),
                        cost_method,
                    )
                    profit = gain - fee
                    lots_map[entity_id] = remaining
                row["qty"] = old_qty - close_qty
                row["realized"] = _r(float(row.get("realized", 0.0)) + profit)
                state["realized"] = _r(state["realized"] + profit)
                state["cash"] = _r(state["cash"] + close_qty * price - fee)
                if row["qty"] == 0:
                    row["avg_cost"] = 0.0
                    lots_map[entity_id] = []
                elif cost_method in ("fifo", "lifo"):
                    rest = lots_map.get(entity_id) or []
                    rest_qty = sum(int(lot["qty"]) for lot in rest)
                    if rest_qty > 0:
                        row["avg_cost"] = _r(
                            sum(int(lot["qty"]) * float(lot["price"]) for lot in rest)
                            / rest_qty
                        )
            row["last_price"] = _r(price)
            positions[entity_id] = row
            state["turnover"] = _r(state["turnover"] + notional)
            state["updates"] += 1
            changed = True
        if changed:
            equity = state["cash"] + sum(
                int(row.get("qty", 0)) * float(row.get("last_price", 0.0))
                for row in positions.values()
            )
            snapshots.append(
                {
                    "cash": _r(state["cash"]),
                    "positions": copy.deepcopy(positions),
                    "equity": _r(equity),
                    "realized": _r(state["realized"]),
                    "turnover": _r(state["turnover"]),
                    "date": str(state["last_date"] or ""),
                }
            )
    return {"state": state, "snapshots": snapshots}


def test_wiring():
    """【position.book｜DSL 实例与接线｜合｜R-F01-177/R-F04-196/197/198/202/203/250/R-F10-018】

    节点/类/工厂三层接线：节点 dict 逐字段、state 11 键初值、
    initial_cash/out_kinds、stats 初值（含 G4 dividends/adjustments）。
    """
    node = _node()
    assert node == _NODE
    body = None
    for candidate in BUSINESS_DSL["bodies"]:
        if candidate.get("id") == BODY_ID:
            body = candidate
            break
    assert body is not None
    from backtest.runner import build_system

    graph = None
    system = build_system(BUSINESS_DSL, seed=7, register_timers=True)
    from conftest import Graph

    graph = Graph(system)
    ledger = graph.body(BODY_ID)
    assert ledger.id == BODY_ID
    assert ledger.label == "持仓簿"
    assert ledger.subscribe == [
        "position.update", "market.bar.clean", "position.adjustment.delay"]
    assert ledger.produce == ["position.snapshot"]
    assert ledger.out_kinds == ["position.snapshot"]
    assert ledger.cost_method == "avg"
    assert ledger.initial_cash == 1000000.0
    state = ledger.state
    assert sorted(state) == [
        "adjustments",
        "cash",
        "cost_method",
        "dividends",
        "last_date",
        "lots",
        "marks",
        "positions",
        "realized",
        "turnover",
        "updates",
    ]
    assert state["cash"] == 1000000.0
    assert state["cost_method"] == "avg"
    assert state["positions"] == {}
    assert state["lots"] == {}
    assert state["realized"] == 0.0
    assert state["turnover"] == 0.0
    assert state["updates"] == 0
    assert state["marks"] == 0
    assert state["last_date"] == ""
    assert state["dividends"] == 0.0
    assert state["adjustments"] == 0
    assert ledger.stats() == {
        "updates": 0,
        "marks": 0,
        "positions": 0,
        "cash": 1000000.0,
        "equity": 1000000.0,
        "realized": 0.0,
        "turnover": 0.0,
        "dividends": 0.0,
        "adjustments": 0,
    }
    assert BODY_ID in graph.engine.subscription_table.get("position.update", ())
    assert BODY_ID in graph.engine.subscription_table.get("market.bar.clean", ())
    assert BODY_ID in graph.engine.subscription_table.get(
        "position.adjustment.delay", ())


def test_natural_inert_26f(make_graph):
    """【position.book｜用例｜正｜R-F04-203/R-F04-196】

    自然 26f 全惰性：40 根 bar 已达簿但零持仓 → 零盯市零快照，
    stats/state 全初值（真实输入下的空账本）。
    """
    graph = make_graph(dsl=BUSINESS_DSL)
    graph.run(26)
    delivered = _delivered(graph)
    assert len(delivered) == 40
    assert all(r["envelope"]["kind"] == "market.bar.clean" for r in delivered)
    assert _snaps(graph) == []
    ledger = graph.body(BODY_ID)
    assert ledger.stats() == {
        "updates": 0,
        "marks": 0,
        "positions": 0,
        "cash": 1000000.0,
        "equity": 1000000.0,
        "realized": 0.0,
        "turnover": 0.0,
        "dividends": 0.0,
        "adjustments": 0,
    }
    state = ledger.state
    assert state["positions"] == {}
    assert state["lots"] == {}
    assert state["updates"] == 0
    assert state["marks"] == 0
    assert state["last_date"] == ""
    assert state["dividends"] == 0.0
    assert state["adjustments"] == 0


def test_natural_events_second_source_60f(make_graph):
    """【position.book｜用例｜正｜R-F01-177/R-F04-195/196/198/202/203】

    自然 60f 第二源：重放 108 根 bar + 3 笔买入 + 6 件调整 → 21 件
    快照逐件比对；首件 verbatim（三行持仓、equity 999999.681827）；
    末 stats/lots 锚点（adjustments=6、dividends=0.0、lots 全清）；
    marks=48=16 批×3 行。
    """
    graph = make_graph(dsl=BUSINESS_DSL)
    graph.run(60)
    delivered = _delivered(graph)
    bars = [r for r in delivered if r["envelope"]["kind"] == "market.bar.clean"]
    updates = [r for r in delivered if r["envelope"]["kind"] == "position.update"]
    adjustments = [
        r for r in delivered if r["envelope"]["kind"] == "position.adjustment"]
    assert len(bars) == 108
    assert len(updates) == 3
    # G4 闭环：60f 内 6 件公司行为调整落账（corp 产 7 件，末件滞留
    # delay1 缓冲——尾批滞留怪癖）
    assert len(adjustments) == 6
    replay = _replay(delivered)
    snaps = _snaps(graph)
    assert len(snaps) == 21
    assert snaps == replay["snapshots"]
    assert snaps[0] == _NATURAL60_FIRST
    ledger = graph.body(BODY_ID)
    assert ledger.stats() == _NATURAL60_STATS
    assert ledger.state["lots"] == _NATURAL60_LOTS
    assert ledger.state["updates"] == 3
    assert ledger.state["marks"] == 48
    assert ledger.state["positions"] == replay["state"]["positions"]
    assert ledger.state["cash"] == replay["state"]["cash"]
    assert ledger.state["dividends"] == 0.0
    assert ledger.state["adjustments"] == 6
    assert ledger.state["last_date"] == ""


def test_injected_buy_position_and_snapshot(make_graph):
    """【position.book｜用例｜正｜R-F01-177/R-F04-196】

    开仓：买 2@10 fee0.1 → 行/lots/现金/换手/快照逐字段。
    """
    graph = make_graph(dsl=BUSINESS_DSL)
    _update(graph, "NEWA.SZ", 2, 10.0, fee=0.1)
    graph.run(1)
    ledger = graph.body(BODY_ID)
    state = ledger.state
    assert state["cash"] == 999979.9
    assert state["positions"] == {
        "NEWA.SZ": {"qty": 2, "avg_cost": 10.0, "last_price": 10.0, "realized": 0.0}
    }
    assert state["lots"] == {"NEWA.SZ": [{"qty": 2, "price": 10.0}]}
    assert state["turnover"] == 20.0
    assert state["updates"] == 1
    assert state["marks"] == 0
    assert state["realized"] == 0.0
    snaps = _snaps(graph)
    assert len(snaps) == 1
    assert snaps[0] == {
        "cash": 999979.9,
        "positions": {"NEWA.SZ": {"qty": 2, "avg_cost": 10.0, "last_price": 10.0, "realized": 0.0}},
        "equity": 999999.9,
        "realized": 0.0,
        "turnover": 20.0,
        "date": "",
    }
    replay = _replay(_delivered(graph))
    assert snaps == replay["snapshots"]


def test_injected_partial_sell_avg_keeps_lots(make_graph):
    """【position.book｜用例｜正｜R-F01-177/R-F04-198】

    减仓（avg）：买 3@10 fee0.1 → 卖 1@12 fee0.05 → realized 1.95、
    现金 999981.85、lots 不随 avg 部分平仓消减（仍 [{3,10.0}]）。
    """
    graph = make_graph(dsl=BUSINESS_DSL)
    _update(graph, "NEWA.SZ", 3, 10.0, fee=0.1)
    graph.run(1)
    _update(graph, "NEWA.SZ", -1, 12.0, fee=0.05)
    graph.run(1)
    ledger = graph.body(BODY_ID)
    state = ledger.state
    assert state["cash"] == 999981.85
    assert state["realized"] == 1.95
    assert state["positions"]["NEWA.SZ"] == {
        "qty": 2,
        "avg_cost": 10.0,
        "last_price": 12.0,
        "realized": 1.95,
    }
    assert state["lots"] == {"NEWA.SZ": [{"qty": 3, "price": 10.0}]}
    assert state["turnover"] == 42.0
    assert state["updates"] == 2
    snaps = _snaps(graph)
    assert len(snaps) == 2
    assert snaps == _replay(_delivered(graph))["snapshots"]


def test_injected_sell_all_clears_row(make_graph):
    """【position.book｜用例｜正｜R-F01-177】

    平仓：买 2@10 → 卖 2@11 → qty 0、avg_cost 归零、lots 置空、
    realized 1.98。
    """
    graph = make_graph(dsl=BUSINESS_DSL)
    _update(graph, "NEWA.SZ", 2, 10.0, fee=0.1)
    graph.run(1)
    _update(graph, "NEWA.SZ", -2, 11.0, fee=0.02)
    graph.run(1)
    state = graph.body(BODY_ID).state
    assert state["positions"]["NEWA.SZ"] == {
        "qty": 0,
        "avg_cost": 0.0,
        "last_price": 11.0,
        "realized": 1.98,
    }
    assert state["lots"] == {"NEWA.SZ": []}
    assert state["cash"] == 1000001.88
    assert state["turnover"] == 42.0
    snaps = _snaps(graph)
    assert len(snaps) == 2
    assert snaps == _replay(_delivered(graph))["snapshots"]


def test_injected_oversell_clamped_turnover_quirk(make_graph):
    """【position.book｜用例｜反｜R-F01-177/R-F04-198】

    超卖钳制：买 2@10 → 卖 signed −5@12 → close_qty=min(5,2)=2 只
    平 2（现金 +24、realized 4.0、qty 0）；但 turnover 记全量请求名
    义 5×12=60（总 80=20+60）——实际行为，记 verdicts。
    """
    graph = make_graph(dsl=BUSINESS_DSL)
    _update(graph, "NEWA.SZ", 2, 10.0, fee=0.0)
    graph.run(1)
    _update(graph, "NEWA.SZ", -5, 12.0, fee=0.0)
    graph.run(1)
    state = graph.body(BODY_ID).state
    assert state["positions"]["NEWA.SZ"] == {
        "qty": 0,
        "avg_cost": 0.0,
        "last_price": 12.0,
        "realized": 4.0,
    }
    assert state["cash"] == 1000004.0
    # 怪癖：钳制只影响现金/持仓，turnover 仍按请求全量名义累计
    assert state["turnover"] == 80.0
    snaps = _snaps(graph)
    assert len(snaps) == 2
    assert snaps == _replay(_delivered(graph))["snapshots"]


def test_injected_close_all_closes_and_empty_ignored(make_graph):
    """【position.book｜用例｜正｜R-F01-177】

    close_all：按当前持仓量平（买 3@10 → close_all@12 → realized
    6.0）；空仓 close_all（old_qty=0 → signed=0）→ 跳过：无新快照
    无 updates 增量。
    """
    graph = make_graph(dsl=BUSINESS_DSL)
    _update(graph, "NEWA.SZ", 3, 10.0, fee=0.1)
    graph.run(1)
    _update(graph, "NEWA.SZ", 0, 12.0, close_all=True)
    graph.run(1)
    snaps_before = len(_snaps(graph))
    state = graph.body(BODY_ID).state
    assert state["positions"]["NEWA.SZ"] == {
        "qty": 0,
        "avg_cost": 0.0,
        "last_price": 12.0,
        "realized": 6.0,
    }
    assert state["updates"] == 2
    # 空仓 close_all：signed=0 → continue，无变化无产出
    _update(graph, "NEWB.SZ", 0, 12.0, close_all=True)
    graph.run(1)
    state = graph.body(BODY_ID).state
    assert state["updates"] == 2
    assert "NEWB.SZ" not in state["positions"]
    assert len(_snaps(graph)) == snaps_before
    assert _snaps(graph) == _replay(_delivered(graph))["snapshots"]


def test_injected_sell_without_position_ignored(make_graph):
    """【position.book｜用例｜反｜R-F04-196】

    无仓卖出：close_qty=min(2,0)=0 → continue → 零快照零行零
    updates，现金不动（不可开空仓）。
    """
    graph = make_graph(dsl=BUSINESS_DSL)
    _update(graph, "NEWA.SZ", -2, 10.0, fee=0.0)
    graph.run(1)
    ledger = graph.body(BODY_ID)
    assert _snaps(graph) == []
    assert ledger.state["positions"] == {}
    assert ledger.state["updates"] == 0
    assert ledger.state["cash"] == 1000000.0
    assert ledger.state["turnover"] == 0.0


def test_injected_skip_degenerate_updates(make_graph):
    """【position.book｜用例｜反｜R-F04-195】

    退化成交跳过：signed=0 / price=0.0 / price=-5.0 三变体全部
    continue → 零快照零行零 updates。
    """
    graph = make_graph(dsl=BUSINESS_DSL)
    _update(graph, "NEWA.SZ", 0, 10.0)
    _update(graph, "NEWB.SZ", 1, 0.0)
    _update(graph, "NEWC.SZ", 1, -5.0)
    graph.run(1)
    ledger = graph.body(BODY_ID)
    assert _snaps(graph) == []
    assert ledger.state["positions"] == {}
    assert ledger.state["updates"] == 0
    assert ledger.state["cash"] == 1000000.0


def test_injected_bar_marking_and_date(make_graph):
    """【position.book｜用例｜正｜R-F04-203】

    bar 盯市：已知行 close15 → marks=1、last_price 15.0；未知符号
    close99 忽略；close 0.0/-5.0 跳过；date "2024-01-05T12:00:00"
    截断 [:10] → 快照 date "2024-01-05"。
    """
    graph = make_graph(dsl=BUSINESS_DSL)
    _update(graph, "NEWA.SZ", 2, 10.0, fee=0.1)
    graph.run(1)
    _bar(graph, "NEWA.SZ", 15.0, date="2024-01-05T12:00:00")
    _bar(graph, "UNKNOWN.SZ", 99.0)
    _bar(graph, "NEWA.SZ", 0.0)
    _bar(graph, "NEWA.SZ", -5.0)
    graph.run(1)
    ledger = graph.body(BODY_ID)
    state = ledger.state
    assert state["marks"] == 1
    assert state["positions"]["NEWA.SZ"]["last_price"] == 15.0
    assert state["last_date"] == "2024-01-05"
    snaps = _snaps(graph)
    assert len(snaps) == 2
    assert snaps[1]["date"] == "2024-01-05"
    assert snaps[1]["equity"] == 1000009.9
    assert snaps == _replay(_delivered(graph))["snapshots"]


def test_g4_chain_dividend_lands(make_graph):
    """【position.book｜用例｜合｜R-F04-202】

    G4 全链（dividend）：买 1000@10 → 注入分红公告（每股 0.2）→
    corp 产 position.adjustment（cash_delta 200.0）→ delay1 帧批缓
    冲（先滞留：adjustments 0、buf 1 批）→ 触发批释放 → 账本落
    账：cash 990200.0、dividends 200.0、adjustments 1、快照 equity
    1000200.0；第二源重放逐件比对。
    """
    graph = make_graph(dsl=BUSINESS_DSL)
    _update(graph, "NEWA.SZ", 1000, 10.0)
    graph.run(2)  # 快照达 corp，缓存持仓
    _corp_action(graph, "NEWA.SZ", {"action": "dividend", "cash": 0.2})
    graph.run(2)  # corp 产调整、delay1 入缓冲
    # 尾批滞留怪癖：无后续批不释放（T7 同构）
    delay = graph.body("position.corporate_action.delay1")
    assert graph.body(BODY_ID).state["adjustments"] == 0
    assert len(delay.state["buf"]) == 1
    _release_trigger(graph)
    graph.run(2)  # delay1 弹最旧批 → 账本落账
    ledger = graph.body(BODY_ID)
    state = ledger.state
    assert state["cash"] == 990200.0
    assert state["dividends"] == 200.0
    assert state["adjustments"] == 1
    assert state["positions"]["NEWA.SZ"] == {
        "qty": 1000, "avg_cost": 10.0, "last_price": 10.0, "realized": 0.0}
    assert len(delay.state["buf"]) == 1  # 释放触发批滞留缓冲
    snaps = _snaps(graph)
    assert len(snaps) == 2
    assert snaps[1]["equity"] == 1000200.0
    assert snaps == _replay(_delivered(graph))["snapshots"]
    corp = graph.body("position.corporate_action")
    assert corp.state["processed"] == 1
    assert corp.state["dividends"] == 200.0


def test_g4_chain_split_equity_invariant(make_graph):
    """【position.book｜用例｜正｜R-F04-202】

    G4 全链（split）：买 1000@10 → 拆股 ratio 2 → qty 2000、
    avg_cost 5.0、lots 同比缩放 [{2000, 5.0}]、盯市价 10.0→5.0 →
    调整瞬间权益不变（前后快照 equity 1000000.0 逐字相等）。
    """
    graph = make_graph(dsl=BUSINESS_DSL)
    _update(graph, "NEWA.SZ", 1000, 10.0)
    graph.run(2)
    _corp_action(graph, "NEWA.SZ", {"action": "split", "ratio": 2})
    graph.run(2)
    _release_trigger(graph)
    graph.run(2)
    state = graph.body(BODY_ID).state
    assert state["positions"]["NEWA.SZ"] == {
        "qty": 2000, "avg_cost": 5.0, "last_price": 5.0, "realized": 0.0}
    assert state["lots"] == {"NEWA.SZ": [{"qty": 2000, "price": 5.0}]}
    assert state["cash"] == 990000.0
    assert state["adjustments"] == 1
    assert state["dividends"] == 0.0
    snaps = _snaps(graph)
    assert len(snaps) == 2
    assert snaps[0]["equity"] == 1000000.0
    assert snaps[1]["equity"] == 1000000.0
    assert snaps == _replay(_delivered(graph))["snapshots"]


def test_g4_chain_delisting_lands(make_graph):
    """【position.book｜用例｜正｜R-F04-202】

    G4 全链（delisting）：买 100@8 → 退市 → qty/avg_cost/盯市价
    归零、lots 清空（键删除）、equity=cash=999200.0、adjustments 1。
    """
    graph = make_graph(dsl=BUSINESS_DSL)
    _update(graph, "NEWA.SZ", 100, 8.0)
    graph.run(2)
    _corp_action(graph, "NEWA.SZ", {"action": "delisting"})
    graph.run(2)
    _release_trigger(graph)
    graph.run(2)
    state = graph.body(BODY_ID).state
    assert state["positions"]["NEWA.SZ"] == {
        "qty": 0, "avg_cost": 0.0, "last_price": 0.0, "realized": 0.0}
    assert state["lots"] == {}
    assert state["cash"] == 999200.0
    assert state["adjustments"] == 1
    snaps = _snaps(graph)
    assert len(snaps) == 2
    assert snaps[1]["equity"] == 999200.0
    assert snaps == _replay(_delivered(graph))["snapshots"]


def test_g4_unknown_action_via_corp_skipped(make_graph):
    """【position.book｜用例｜反｜R-F04-202】

    G4 反例（经 corp）：未知动作 "reverse_split" → corp else 分支
    跳过（processed 0、零 position.adjustment 事件）→ 账本零调整
    零新快照。
    """
    graph = make_graph(dsl=BUSINESS_DSL)
    _update(graph, "NEWA.SZ", 10, 10.0)
    graph.run(2)
    _corp_action(graph, "NEWA.SZ", {"action": "reverse_split"})
    graph.run(3)
    corp = graph.body("position.corporate_action")
    assert corp.state["processed"] == 0
    assert graph.trace_events(kind="position.adjustment") == []
    ledger = graph.body(BODY_ID)
    assert ledger.state["adjustments"] == 0
    assert len(_snaps(graph)) == 1


def test_g4_unknown_action_direct_skipped(make_graph):
    """【position.book｜用例｜反｜R-F04-202】

    G4 反例（直达 delay 流）：未知动作调整事件直注
    position.adjustment.delay → 账本 _run else 分支 continue →
    adjustments 不增、持仓不动、无新快照。
    """
    graph = make_graph(dsl=BUSINESS_DSL)
    _update(graph, "NEWA.SZ", 10, 10.0)
    graph.run(1)
    graph.submit(
        "position.adjustment.delay",
        "Evt",
        "position.adjustment",
        "NEWA.SZ",
        {"action": "weird", "old_qty": 10, "new_qty": 999,
         "old_cost": 10.0, "new_cost": 1.0, "cash_delta": 0.0,
         "as_of": 1.2},
    )
    graph.run(1)
    ledger = graph.body(BODY_ID)
    assert ledger.state["adjustments"] == 0
    assert ledger.state["positions"]["NEWA.SZ"] == {
        "qty": 10, "avg_cost": 10.0, "last_price": 10.0, "realized": 0.0}
    assert len(_snaps(graph)) == 1


def test_cost_method_fifo_variant(make_graph):
    """【position.book｜用例｜正｜R-F04-197】

    fifo：买 2@10 + 买 3@20 + 卖 4@30（fee 0）→ 先结转首批
    （gain 40+20=60）、余批 [{1,20.0}]、avg_cost 重算 20.0、
    realized 60.0、现金 1000040.0。
    """
    graph = make_graph(dsl=dsl_variant(BODY_ID, params={"cost_method": "fifo"}))
    _update(graph, "NEWA.SZ", 2, 10.0)
    _update(graph, "NEWA.SZ", 3, 20.0)
    _update(graph, "NEWA.SZ", -4, 30.0)
    graph.run(1)
    state = graph.body(BODY_ID).state
    assert state["positions"]["NEWA.SZ"] == {
        "qty": 1,
        "avg_cost": 20.0,
        "last_price": 30.0,
        "realized": 60.0,
    }
    assert state["lots"] == {"NEWA.SZ": [{"qty": 1, "price": 20.0}]}
    assert state["cash"] == 1000040.0
    assert state["turnover"] == 200.0
    snaps = _snaps(graph)
    assert len(snaps) == 1
    assert snaps == _replay(_delivered(graph), cost_method="fifo")["snapshots"]


def test_cost_method_lifo_variant(make_graph):
    """【position.book｜用例｜正｜R-F04-197】

    lifo：同流 → 后批先结转（gain 30+20=50）、余批 [{1,10.0}]、
    avg_cost 10.0、realized 50.0、现金 1000030.0。
    """
    graph = make_graph(dsl=dsl_variant(BODY_ID, params={"cost_method": "lifo"}))
    _update(graph, "NEWA.SZ", 2, 10.0)
    _update(graph, "NEWA.SZ", 3, 20.0)
    _update(graph, "NEWA.SZ", -4, 30.0)
    graph.run(1)
    state = graph.body(BODY_ID).state
    assert state["positions"]["NEWA.SZ"] == {
        "qty": 1,
        "avg_cost": 10.0,
        "last_price": 30.0,
        "realized": 50.0,
    }
    assert state["lots"] == {"NEWA.SZ": [{"qty": 1, "price": 10.0}]}
    # 现金流与成本方法无关：1000000-20-60+120
    assert state["cash"] == 1000040.0
    assert state["realized"] == 50.0
    snaps = _snaps(graph)
    assert len(snaps) == 1
    assert snaps == _replay(_delivered(graph), cost_method="lifo")["snapshots"]


def test_config_cash_variant(make_graph):
    """【position.book｜用例｜合｜R-F04-159】

    cash=500000 变体：state/initial_cash/stats 三处一致。
    """
    graph = make_graph(dsl=dsl_variant(BODY_ID, params={"cash": 500000.0}))
    ledger = graph.body(BODY_ID)
    assert ledger.state["cash"] == 500000.0
    assert ledger.initial_cash == 500000.0
    stats = ledger.stats()
    assert stats["cash"] == 500000.0
    assert stats["equity"] == 500000.0


def test_config_cash_silent_coercion(make_graph):
    """【position.book｜用例｜合｜R-F04-159】

    cash="500000"（数值字符串）经 _require_float 静默强转为
    500000.0——缺口记 verdicts（非数值仍报错）。
    """
    graph = make_graph(dsl=dsl_variant(BODY_ID, params={"cash": "500000"}))
    assert graph.body(BODY_ID).state["cash"] == 500000.0


@pytest.mark.parametrize(
    ("case_id", "cash"),
    [("cash_zero", 0.0), ("cash_negative", -100.0)],
    ids=["cash=0", "cash=negative"],
)
def test_config_cash_not_positive(make_graph, case_id, cash):
    """【position.book｜配置反例｜反｜R-F04-159】

    cash<=0 → ConfigError「持仓簿初始现金必须为正: position.book」
    （工厂 L2715-2716）。
    """
    with pytest.raises(ConfigError, match="持仓簿初始现金必须为正: position\\.book"):
        make_graph(dsl=dsl_variant(BODY_ID, params={"cash": cash}))


def test_config_bad_cost_method(make_graph):
    """【position.book｜配置反例｜反｜R-F04-197】

    cost_method="bogus" → ctor ValueError 被工厂包装为 ConfigError
    「持仓簿 position.book 配置非法: 成本方法必须是 avg/fifo/lifo:
    'bogus'」。
    """
    with pytest.raises(
        ConfigError,
        match=r"持仓簿 position\.book 配置非法: 成本方法必须是 avg/fifo/lifo: 'bogus'",
    ):
        make_graph(dsl=dsl_variant(BODY_ID, params={"cost_method": "bogus"}))


def test_config_empty_cost_method_default_avg(make_graph):
    """【position.book｜用例｜合｜R-F04-197】

    cost_method="" → str(params.get(...) or "avg") 静默回默认 avg
    ——缺口记 verdicts（空串未报错）。
    """
    graph = make_graph(dsl=dsl_variant(BODY_ID, params={"cost_method": ""}))
    ledger = graph.body(BODY_ID)
    assert ledger.state["cost_method"] == "avg"
    assert ledger.cost_method == "avg"


def test_determinism_replay(make_graph):
    """【position.book｜用例｜正｜R-F04-250】

    复跑等价：同 DSL 同种子 60f 两遍 digest 全等（真实引擎确定
    性）。LAST。
    """
    first = replay_digest(make_graph, BUSINESS_DSL, 60, seed=7)
    second = replay_digest(make_graph, BUSINESS_DSL, 60, seed=7)
    assert first == second
